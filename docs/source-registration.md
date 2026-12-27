# Source registration: a source's lines live in the source's own files

Decision D34 (12 November 2026). Until now every new source appended lines to the same shared files, so two
source pull requests always conflicted and were merged one at a time or as hand-built merge trains. The rule
now: **adding a source touches only files that belong to that source.** The shared files keep what they
held on 12 November (nothing was moved, so open pull requests still merge) and take no new source lines. The
code lists every source adds rows to followed on 13 November (D36, below).

## Where a new source's lines go

| Was appended to | A new source writes instead | How it is found |
|---|---|---|
| `pipeline.yml`, `source` options | nothing | the input is free text; the plan job refuses an id that is not `ingestion/sources/<source>.yaml` or `platform` (`run.py plan` checks again) |
| `ingestion/common/lineage.py`, `SOURCES` | nothing | `lineage.sources()`: every declared source with `bronze.load` in `activities` |
| `warehouse/warehouse.yaml`, `gold` | `gold:` in `ingestion/sources/<source>.yaml` | `warehouse/declared.py` `gold()` = `warehouse.yaml` + every source's list |
| `warehouse/warehouse.yaml`, `full_rebuild` | `full_rebuild:` in `ingestion/sources/<source>.yaml` (`model: {rows: …}`, measured count in a comment) | `warehouse/declared.py` `full_rebuild()` |
| `warehouse/models/bronze/sources.yml` | `warehouse/models/bronze/<source>.yml` (one `sources:` entry named after the source) | dbt reads every YAML file under `models/` |
| `warehouse/models/gold/_gold.yml` | `warehouse/models/gold/_<source>.yml` for the source's own models | dbt reads every YAML file under `models/` |
| `poc_blocks.sql`: block macros, `poc_block_models()`, `poc_activated_blocks()`, the union in `poc_observations()` | `warehouse/macros/sources/<source>.sql`: the block macros and `poc_source__<source>()` | `macros/source_registration.sql` finds the macros by name |
| `poc_map_geography.sql`: a CTE and a union branch | `poc_geography__<source>()` in the same `warehouse/macros/sources/<source>.sql` | the same |
| `docs/sources.md` | `docs/sources/<source>.md` (the same section, as its own file) | – |
| the value-range test: a row of `bounds` (`warehouse/tests/kpi_value_range.sql` since D51) | `warehouse/macros/value_range/<source>.sql`: `poc_value_range__<source>()` with the bounds | the test finds the macros by name (below, "Value ranges") |
| `warehouse/seeds/source.csv`, `licence.csv`, `kpi.csv`, `kpi_measure.csv`, `kpi_v2_map.csv`, `unit.csv`, `unit_map.csv`, `unit_decimals.csv` | `warehouse/seed_rows/<list>/<source>.csv` (the list's header, then the source's rows; D36, below) | the model `warehouse/models/gold/seed_rows/<list>.sql` reads every CSV file of the folder; Python reads `warehouse/seed_rows.py` `rows()` |
| `warehouse/observations.py`, `SOURCES`: the per-block Gold entry of a source whose Silver is dbt tables | `gold_observations:` in `ingestion/sources/<source>.yaml` (tables and build stages, `geo_map`, lookups, `breakdown_dataset`; [gold-coverage.md](gold-coverage.md)) | `observations.py` reads every source's YAML (`declared_entry()`) |
| `docs/gold-coverage.md`, decision 5: a per-block source's measure-key bullet and its cells bullet | a section "Gold by rule" in `docs/sources/<source>.md` | – |
| `ingestion/register.yaml`: the source's entry in one list of every entry | `ingestion/register/<id lower>.yaml` (the entry as its own file; D42) | readers use `ingestion/common/register.py` `entries()` |
| `warehouse/seeds/_seeds.yml`: the properties (description, `column_types`, tests) of a dbt seed that one source owns | `warehouse/seeds/_<source_system>.yml` (`version: 2`, `seeds:`); the CSV is its own file `warehouse/seeds/<seed>.csv` and the table is in the source's `gold:` | dbt reads every YAML file under `seeds/`; `repo_check` (`seed files`, below) |

An approved entry of the register must also state how often its publisher has news (`releases`, one of the words in
`ingestion/common/rhythm.py`) and the longest silence we accept (`longest_silence_days`). These two values, not our own
schedule, decide whether a source is late. `python -m ingestion.common.register --check` names every approved entry that
lacks them or whose silence is shorter than its rhythm; `--state` prints both values of the entries in order.

`warehouse.yaml` keeps what belongs to no single source: conformed dimensions, facts, seeds and their
ceilings.
`models/bronze/sources.yml` keeps the tables of no single source's Bronze (the Silver tables the loaders write
per entity, `gold.coverage`) and `models/gold/_gold.yml` the shared Gold models; the entries of the sources
registered before D34 moved to their own files on 16 November.

### The Gold registration file

`warehouse/macros/sources/<source_system>.sql` (the file name is the `source.csv` key):

```sql
{% macro poc_example_blocks() %}
    select * from (values ('rates', 'Example rates')) as t (entity, block_name)
{% endmacro %}

{% macro poc_source__example() %}
    {{ return({
        'block_model': 'poc_build_example',
        'activated': "select 'example', entity, block_name from (" ~ poc_example_blocks() ~ ")",
    }) }}
{% endmacro %}

{% macro poc_geography__example() %}
example as (
    select
        'example' as source_system,
        g.iso3 as source_code,
        g.geography_key
    from geo as g
    where g.level_name = 'country' and g.iso3 is not null
)
{% endmacro %}
```

- `poc_source__<source>()` returns `block_model` and either `activated` (one select of source_system,
  block_id, block_name, in that order) or `blocks` (`[[block_id, block_name], …]` for a short fixed list).
  `poc_block_models()`, `poc_observations()` and `poc_activated_blocks()` include it; the waiting-block
  rule of `warehouse/changed.py` (tag `gold_block`) is unchanged.
- `poc_source__<source>()` may add `'breakdown_dataset'`: a SQL expression over the common observation columns
  naming the dataset of the source combination dimension (`gold.dim_breakdown.dataset_key`, `breakdown_sk`;
  docs/model.md "Source-specific dimensions on subject facts", rule 1) when one block holds more than eight
  breakdown dimensions. Its value equals or starts with `<source_system>:<block_id>:`
  (`tests/dim_breakdown_dataset_key.sql`); un_sdg declares `'measure_key'`. Without it the dataset is
  `<source_system>:<block_id>`. `block_id`, the build stage, `dim_measure` and coverage are unchanged by it.
  A per-block (D35) source declares the same under `gold_observations:` in its `ingestion/sources/<source>.yaml`
  (`breakdown_dataset: "<expression>"`, [gold-coverage.md](gold-coverage.md) section 2; gus_psr2020 declares its
  table): `warehouse/observations.py` puts it in place of the block's key in the combination dimension, the series
  and the fact rows; the expression must be constant within a series, or the block is rejected.
- `poc_geography__<source>()` is optional (a source without areas maps to `_Z` in its build stage). It
  holds CTE text: one CTE named `<source_system>` with `source_system, source_code, geography_key`, helper
  CTEs named `<source_system>_<x>`. It is placed right after `geo`, so it may read `geo` and any `ref()`,
  not the CTEs of other sources. Prefer static lists and `geo` (iso2, iso3, wb_code) over the
  source's own Silver table, so the shared model never waits for a new source.
- Registered sources are placed in name order (in the geography map closed by an empty branch; the activated
  blocks under the column names `source_system, block_id, block_name`, so a select need not name them): the
  compiled SQL depends on which sources exist, never on the order pull requests were merged.
- A block that emits other source_systems too (`poc_build_public_finance`: mf_public_debt, mf_treasury_debt,
  mf_state_budget, krus) is registered by one source, whose `activated` select lists every source's blocks, and
  names the others in its config meta `source_systems` (`warehouse/changed.py`).
- The build stage itself is `warehouse/models/gold_stage/poc_build_<source>.sql` (alias `build_<source>`, tag
  `gold_block`): dbt builds that folder into the namespace `gold_stage` (Gold redesign P2), so the source's `gold:`
  lists it as `gold_stage.build_<source>`. A source's other staging models (`poc_src_*`, its own `*_check`) go there
  too; `warehouse/models/gold/` keeps facts, dimensions and bridges (and, until P5 and P6 of the Gold redesign, entity
  and catalogue tables), and `repo_check` (`gold namespaces`) fails a staging model there. The properties file stays
  `warehouse/models/gold/_<source>.yml`.

How the macros are found: dbt gives a macro every project macro by name in `context`;
`poc_registered(prefix)` lists those starting with `poc_source__` or `poc_geography__`. `ref()` calls inside
them are recorded at parse time like any other. This is long-standing dbt behaviour but not a documented
interface, so `poc_registered` fails the parse if it cannot find itself there (a dbt upgrade that changes
this fails `check`, it does not drop sources silently). Partial parsing is off (`dbt_project.yml`), because
it cannot follow macros found by name; a full parse takes about five seconds.

## What stays shared, and why

- **The `workflow_dispatch` choice list** cannot be built from files: GitHub reads `options` from the
  workflow file itself. It became a free-text input validated in the plan job. The text also names the run's
  concurrency group before the plan job runs, so a typed `scheduler` or a text with a hyphen gets a group of
  its own, and a source id may only be lower-case letters, digits and `_` (`run.py`). Cost: the owner types the
  source id instead of picking it; a typo fails the plan job in seconds with the message naming the rule.
- **`kpi`, `unit`, `unit_decimals` and `licence` rows** belong to a KPI, a unit or a licence, not to a source, so
  no check can say which file a row belongs in. The rule is the same as for the other lists (next section): the
  pull request that adds the row puts it into the file named after its source. A KPI is a metric under
  `warehouse/semantic_models/kpi/` (D51), not a table.
- **Lines of sources registered before D34** moved to the sources' own files one kind at a time, each move
  proved not to change the resolved lists, the compiled SQL or a build fingerprint. Moved (16 November): the
  sources' Gold tables and row ceilings in `warehouse.yaml` (`gold_stage.build_public_finance` stays, shared by
  the MF family). Moved (25 November): their sections of `docs/sources.md`, one file each in `docs/sources/`
  (the NBP section gave `nbp_interest_rates` and `nbp_bop` their own files; the text is unchanged, headings one
  level up); `docs/sources.md` keeps the register status table and the route matrix of the first five sources.
  Moved (26 November): the geography CTEs of 17 sources from `poc_map_geography.sql` to
  `poc_geography__<source>()` in `macros/sources/<source>.sql` (gus_bdl, gus_dbw, mrpips_unemployment, oecd, gleif,
  gus_teryt, gugik_prg, the five World Bank sources, zus_psz, ecb, un_wpp, unhcr, eea; the World Bank map is
  `poc_world_bank_economies(source_system)` in `world_bank_wdi.sql`, one CTE per source instead of the shared `ids`
  and `wb_family`). The map returns the same rows; the compiled SQL of no other model changed. Moved (26 November,
  second step): the last four, unctad, who, unesco_uis and faostat, which read their own Silver tables through
  `poc_optional_ref`. Their tables stay in the map's config meta `optional_parents` (`warehouse/changed.py` plans by
  it), and `repo_check` now pairs that list with the calls in every `poc_geography__<source>()` as well as the
  model's own text; a call anywhere else in a source's macro file fails the check. The model writes no source's CTE
  any more: the registered CTEs, then one union of them closed by an empty branch (the compiled map has the same 95
  CTEs, text unchanged, and the same 71 branches, now all in name order). Moved (27 November): the Gold blocks of
  the 24 sources in `poc_legacy_block_models()` and `poc_legacy_activated_blocks()` of `poc_blocks.sql`, each
  with the block lists its build model and geography macro read (`poc_eurostat_blocks`, `poc_oecd_areas`, …),
  to `poc_source__<source>()` in `macros/sources/<source>.sql` (new files for nbp, mf_public_debt,
  mf_biala_lista and mf_jst_budgets); the two shared lists are gone and `repo_check` fails if they come back. The
  resolved block list holds the same 113 blocks and the activated list the same 352 rows; the unions of the five
  facts, `poc_dim_series`, `poc_dim_measure`, `poc_dim_unit` and the two checks read the same blocks, now all in
  name order (rows unchanged). `poc_blocks.sql` keeps only what every source shares: `poc_nuts_pl`,
  `poc_woj_makroregion`, `poc_concepts`, `poc_observations` and its helpers. Still shared: the `optional_parents`
  list itself, for the rare source whose map must read its own Silver table (prefer static codes).
  Moved (30 November): the per-block Gold entries of the 29 sources whose Silver is dbt tables, from
  `warehouse/observations.py` `SOURCES` to `gold_observations:` in each source's YAML (comments with them). The
  resolved `SOURCES` is identical (every entry, key order and value types compared); Eurostat, GUS BDL and GUS DBW
  stay in the file, their entries carry code. The `gold.observations` row of `docs/operating.md` and the list in
  `docs/gold-coverage.md` no longer name the sources. Moved (30 November, second step): each source's measure-key
  rule and its rules for cells that are not plain observed values (decision 5 of `docs/gold-coverage.md`), and the
  two GUS BDL geography paragraphs, to a section "Gold by rule" at the end of `docs/sources/<source>.md` (31
  sources; `mf_treasury_debt` points to the public-debt rule it shares). The text is unchanged: a rule written once
  for several sources (ILOSTAT and UNECE; Findex, ICP and WGI; the Ministry of Finance workbooks) keeps its label in
  each of their files. Decision 5 keeps the key's form, the totals rule and the cells principle; the quality gates
  (decision 8) name no source and stay.
  Moved (2 December): the properties of `dbw_area`, the one seed that a single source owns (GUS DBW, D46), from
  `seeds/_seeds.yml` to `seeds/_gus_dbw.yml`. The manifest has the same seed config, tests and compiled SQL and
  every build fingerprint is unchanged (only the seed's `patch_path` differs, which no fingerprint reads). The
  other seeds of `_seeds.yml` are shared or predate D34 (topics, news outlets, release calendar, v2 lists) and stay.

## Value ranges

`warehouse/tests/kpi_value_range.sql` fails every value of a defined KPI (a metric under `semantic_models/kpi/`)
outside its KPI × source bound, and every value without one; it reads the facts through `gold.bridge_kpi_measure`,
the rows `gold.publish` exports (D51; before it, `tests/metrics_value_range.sql` read the metrics tables). Each
source added a row to its `bounds` and a branch to its `metrics` union at the same two places, so
after D36 it was the main cause of conflicts between source pull requests (#3002, #3136). Since 16 November a
source declares both in its own file, `warehouse/macros/value_range/<source_system>.sql`:

```sql
{# Example (#123): highest value and where it was measured (Dev trial 1234567890). #}
{% macro poc_value_range__example() %}
    {{ return({
        'bounds': [
            ['example_rate', '%', '0', '100'],
            ['example_count', 'example:table_1:%', '0', '5e6'],
        ],
    }) }}
{% endmacro %}
```

- A bound is `[concept_key, measure_key_pattern, value_min, value_max]`; the source is the file's. The numbers are
  text, written as SQL reads them (`'5e7'`, `'-0.5'`), so the compiled test shows them as written. The evidence for
  each bound goes into the comment, as before.
- A bound applies once its KPI is defined; until then it is documentation only. The file returns `{'bounds': [...]}`
  and nothing else (`repo_check` `value ranges`; the `models` lists went with the metrics tables, D51).
- The test reads each source's file in name order; it writes no bound itself. It fails the parse on a malformed
  bound or a bound declared twice by one source.
- Moved on 16 November: the bounds and the single-source models of cie_sio, crossref, gugik_prng, gus_culture,
  gus_culture_participation, gus_nsp2021, gus_psr2020, gus_tourism, mrpips_social_assistance, ms_isws, owid,
  policja_statistics, radon, rpwdl, ted_notices and ulc_airports (the compiled test reads the same 116 bounds and 57 models, and returns the
  same rows on the same data). Moved on 27 November: the last 86 bounds written in the test, of 23 sources (bis, ecb,
  eea, eurostat, faostat, gus_bdl, gus_dbw, ilostat, mrpips_unemployment, nbp, nbp_bop, nbp_interest_rates, un_wpp,
  undata, undp_hdr, unece, unesco_uis, unhcr, who, world_bank_findex, world_bank_gem, world_bank_ids, world_bank_wdi),
  each with its evidence comment, and the test's list of 32 shared metrics models, each now in the `models` of every
  source with a bound for its KPI. The compiled test has the same 183 bound rows (same column types) and the same 104
  union branches, now in the sources' order; the final select is unchanged, and no build fingerprint changed.
- Counts and levels cannot be 0 (#2807): for the KPIs in the test's `positive_concepts` (population,
  population_projection, gdp_current_prices, gdp_per_capita, fx_rate) the lower bound is exclusive, whatever the
  source's bound says, so a 0 stored in place of a missing value fails. A 0 that the publisher itself prints goes into
  `published_zeros` (KPI, source, measure, area) with the evidence; the only one is the World Bank's Serbian GDP in
  current dinars, 1990-1992.
- No model calls these macros (`repo_check` `configuration`), and `warehouse/changed.py` keeps
  `macros/value_range/` out of every build fingerprint: a new or changed bound rebuilds nothing. The test runs when
  one of the models it reads is built, as before.

## Code lists kept as rows per source (D36)

Every source added a row to `source.csv` and `licence.csv`, and most added rows to `kpi.csv`, `kpi_measure.csv`,
`kpi_v2_map.csv`, `unit.csv`, `unit_map.csv` and `unit_decimals.csv`. After D34 these rows were the only cause
of conflicts between source pull requests: `merge=union` in `.gitattributes` joins them in a local merge, but
GitHub's own merge does not use it (trial of 12 November: pull requests #2927 and #2928, each appending one row
to `source.csv` after another row was appended on the base, were `mergeable: false`).

Since 13 November each of the eight lists is a folder, `warehouse/seed_rows/<list>/`:

- `_shared.csv` holds the rows from before the split. Rows there are edited in place (a KPI's status, a licence
  text); it takes **no new rows**.
- `<source_system>.csv` holds the rows a source's pull requests add: the same header line, then the rows. In
  `source`, `kpi_measure`, `kpi_v2_map` and `unit_map` every row names its source, and the row goes into that
  source's file. In `kpi`, `unit`, `unit_decimals` and `licence` the row goes into the file of the source whose
  pull request adds it (a unit that two sources need is added once; the second pull request finds it there).
- A file is created by `git add`; nobody appends to a file another pull request appends to, so GitHub has
  nothing to merge. Two pull requests for the same source can still meet in that source's file.
- A ninth list, `measure_name` (O47), uses the same layout but is not edited by source pull requests:
  `batch-labels.yml` step `collect` writes each source's `<source_system>.csv` from the Message Batches run, and
  its `_shared.csv` is the header line only.

A tenth list, `indicator_additivity` (Gold redesign P2, #3633), says how a source's measures add up:
`source_system,measure_key_pattern,additivity,evidence`, in `<source_system>.csv` (the row names its source);
`_shared.csv` is the header line only. `measure_key_pattern` is a LIKE pattern on `measure_key` (empty = every
measure of the source); `gold.dim_indicator` takes the longest matching pattern of the measure's source, and
`tests/indicator_additivity_pattern_ties.sql` fails on two matching patterns of the same length. `additivity` is
`additive` (a flow: events or amounts of the period add up over periods, areas and breakdowns),
`semi_additive_time` (a stock: a count at a date or a period average adds up over areas and breakdowns, not over
periods), `non_additive` (rates, ratios, indices, prices) or `unknown`; `evidence` says why, from the source's
definition or unit. A measure without a row is `non_additive` when its conformed unit is a rate (`unit` `is_rate`),
else `unknown` (a warning per source). A source that adds a KPI aggregated by `sum` (`kpi_v2_map` `aggregation`)
declares its measures here: a sum KPI with a `non_additive` measure fails `tests/dim_indicator_sum_kpi_additivity.sql`.

An eleventh list, `indicator_subject` (Gold redesign P4, #3665), puts a source's measures into a subject area of the
bus matrix: `source_system,measure_key_pattern,domain_key,evidence`, in `<source_system>.csv` (the row names its
source); `_shared.csv` is the header line only. `measure_key_pattern` works as in `indicator_additivity` (longest
pattern of the measure's source wins; `tests/indicator_subject_pattern_ties.sql` fails on a tie, even between rows
of the same domain); `domain_key` is a group or subgroup of `seeds/domain.csv`, whose `subject_area` (a row of
`seeds/subject_area.csv`) is the measure's. Write the rows of a KPI's measures with the KPI's `subgroup_key`
(`tests/dim_indicator_kpi_subject.sql`: all measures of one KPI in one subject area;
`tests/dim_indicator_kpi_subgroup_subject.sql`: that subject area is the one of the KPI's `subgroup_key`, so a
source-wide row cannot carry a KPI into the source's subject; a measure of a published KPI without a subject fails
`tests/dim_indicator_published_kpi_subject.sql`), then a row per block or dataset prefix from the source's own theme
tree; `evidence` names the KPI or the source's theme. A measure without a row is `_U`: it stays in
`gold.<source>_observations` or the build stage and in no subject fact (a warning per source).

`measure_key_pattern` is a SQL LIKE pattern in every list that has it (`indicator_subject`, `indicator_additivity`,
`kpi_measure`, `unit_map`, the value bounds), read without an escape character: `%` matches any run of characters
and `_` matches any one character, and measure keys are full of underscores. `eurostat:EI_LM_%` therefore also matches
`eurostat:EI_LMHR_M:…` (the `_` after `LM` matches the `H`). Because the longest matching pattern wins, such a
wildcard overlap with a longer pattern decides the measure's row without a tie: check that a new shorter pattern
does not catch measures meant for another row (the tie tests catch only patterns of equal length), and write the
pattern down to the code that separates the measures.

Two promotion maps (Gold redesign P3, #3649; docs/model.md "Source-specific dimensions", rule 5), `map_sex` and
`map_age`: `source_system,source_dimension,source_code,<dim>_key,match_type,evidence`, in `<source_system>.csv` (the
row names its source); `_shared.csv` is the header line only. A source with a sex or age breakdown adds one row per
code of that breakdown: `source_dimension` is the breakdown's dimension id as the build writes it (Eurostat `age`, a
DBW dimension id, a dbt build's key; GUS BDL `<subgroup>:n<k>`), `source_code` the code as written, `<dim>_key` a
member of seed `sex` or `age` (an age class not yet in `seeds/age.csv` is added there, its key derived from its
bounds: `tests/age_key_bounds.sql`), `match_type` `exact` only when the code means that member (bounds stated in
the code or label), else `broader`, `narrower` or `partial`; a code with no conformed counterpart (durations,
cohorts, class names without bounds) gets no row and becomes `_X`. Their readers are
`warehouse/models/gold_stage/seed_rows/map_sex.sql` and `map_age.sql` (namespace `gold_stage`).

How the rows reach Gold. The lists are no longer dbt seeds (dbt builds one table per CSV file and cannot union
files it finds by name). `warehouse/models/gold/seed_rows/<list>.sql` is a dbt model named like the seed was, so
`ref('kpi')` and `gold.kpi` are unchanged. It reads `seed_rows/<list>/*.csv` from the checkout with DuckDB
(`read_csv`, every column as text, columns found by header name) and casts the typed columns itself; the tests
that were in `seeds/_seeds.yml` are in `models/gold/seed_rows/_seed_rows.yml`. There is no generation step and
no generated file: `dbt parse`, `dbt run` and `dbt build` work on a fresh checkout from any directory (the
folder is found through dbt's `invocation_args_dict.project_dir`). A trial that built the seeds with
`dbt seed` builds these eight with the Gold models (`dbt run --select path:models/gold`, or
`path:models/gold/seed_rows` alone).

Python (`gold.publish`, the semantic manifest, `repo_check`) reads a list through `warehouse/seed_rows.py`
`rows(<list>)`: the files in file-name order, `_shared.csv` first. That function also reads the lists that are
still dbt seeds (`warehouse/seeds/<list>.csv`: domain, frequency, topics, …; no source adds rows to them).

Differences from a dbt seed, none of which changes a row of 13 November (the eight tables built both ways have
the same columns, types and rows): an empty field is NULL, and the text `null` is now kept as text (dbt's seed
loader read it as NULL); a column's type is the model's cast, not guessed from the values, so one odd row cannot
change it. The docs still call a list by its old file name (`kpi.csv` is the list `kpi`).

**Open pull requests that added rows to `warehouse/seeds/<list>.csv`.** Merge `origin/main`. Git follows the
rename, so the rows arrive in `warehouse/seed_rows/<list>/_shared.csv` (or the old file comes back, when git
could not follow). `python -m ops.repo_check` (`seed files`) names each such file: cut your rows into
`warehouse/seed_rows/<list>/<source_system>.csv` under a copy of the header line.

## Checks

`python -m ops.repo_check` (`configuration`) fails when a source is declared in one place and missing in
another: a `bronze:` table that is no dbt source table; a Silver model in no source's `silver:` list; a
Gold model in no `gold` list or a listed table that no model builds; a full-rebuild model without a
ceiling, or with two; a `poc_build_*` model that is not tagged or not registered, or registered twice; (`gold
namespaces`) a staging model under `warehouse/models/gold/` instead of `models/gold_stage/`; the shared
block lists `poc_legacy_block_models()` or `poc_legacy_activated_blocks()` put back; a value-range file not named after a declared source,
defining another macro than `poc_value_range__<source>`, or such a macro outside `macros/value_range/` or called by
a model; a registration that names no model or no
blocks, sits in the wrong file or names an unknown source; a geography CTE that is not named after its
source or whose name already exists (in `poc_map_geography.sql` or in another source's macro); a
`poc_optional_ref` table the map does not list in `optional_parents`, or one listed and not read;
a `source.csv` or `licence.csv` row missing for a source (`register`); a choice list put back on the
Pipeline `source` input.

`seed files` also checks where a dbt seed is described: a seed listed in one source's `gold:` in
`warehouse/seeds/_<source_system>.yml`, a shared seed (warehouse.yaml `gold`) in `_seeds.yml`; any other YAML file
name under `seeds/` fails.

`seed files` checks the code lists. A dbt seed: a repeated row or key, a second header line, a row with the
wrong number of fields, a last line without a line break (what a union merge can leave behind). A list kept as
rows per source, the same for each file, and: a file that is neither `_shared.csv` nor named after a declared
source; more rows in `_shared.csv` than at the split (`SEED_ROWS_SHARED` in `ops/repo_check.py`); a row of
`source`, `kpi_measure`, `kpi_v2_map`, `unit_map`, `indicator_additivity`, `map_sex` or `map_age` in another source's file; a key on two rows across the
files; a header that differs from the other files (an optional trailing column of `SEED_ROWS_OPTIONAL`, such as
`unit` `symbol_en`, may be left out; a `unit` file that has it needs it on every symbol ending in `.`); a folder without its model, or a model that does not read the
folder or does not name it in its config meta; a seed CSV put back next to its folder.

## Rebuilds

`warehouse/changed.py` fingerprints every model with one digest of the code all models share: everything
under `warehouse/macros/` except `macros/sources/` and `macros/value_range/`, `dimensions/` (not its README),
`dbt_project.yml` and `requirements.txt`.
A change there makes the next scheduled build rebuild every dbt model and seed once ("code changed"). Since 27
November the digest reads each file without its comments and layout (`code_text()`): in SQL and Jinja the Jinja
comments and the `--` comments go and white space outside quotes counts as one space (text inside quotes is
kept); YAML counts as its parsed document; `requirements.txt` without `#` comments. So a comment or
re-indentation of a shared macro rebuilds nothing; a file that does not read cleanly (an unclosed quote) counts
by its bytes, as before. A Jinja comment goes as Jinja renders it: white space that touches it stays (`a{# c #}b`
reads `ab`), and a `-` marker strips the white space beside it. SQL whose quotes the reading does not follow (a
`/* */` comment, a `$` outside quotes, an `E'…'` string) counts by its bytes too, so an apostrophe there cannot
turn a real change into a "comment" (#3342 review). `repo_check` (`configuration`) asserts the cases listed next to
`sql_code()`.

The files under `macros/sources/` enter the fingerprint only of the models that use them
(`source_macro_files()`): a model that calls a macro defined there gets that file, and a model that reaches
the registration macros of `macros/source_registration.sql` (`poc_observations()`, `poc_block_models()`,
`poc_activated_blocks()`, the two geography macros) gets all of them. Calls are taken from dbt's manifest and
from the text of the model and of the macros it reaches, because dbt records no dependency for a macro called
by a built name. So a new source's file rebuilds its own build stage, the geography map, the facts and
dimensions that union the blocks and what is built on them (142 of the 166 Gold models on 12 November), and
no Silver model and no seed. A macro in `macros/sources/` whose name does not start with `poc_` could
replace a dbt macro for every model, so its file counts for every model.

A list kept as rows per source is fingerprinted with its files (the model's config meta `seed_rows` names the
folder): a new or edited file rebuilds that list and what reads it, as an edited seed CSV did. A new source's
rows in `source` and `licence` rebuild `dim_source` and what is built on it; rows in `kpi_measure` or `unit_map`
rebuild the KPI and unit models and the metrics.

## Undo

Revert the pull request of D34: the choice list, `lineage.SOURCES` and the direct reads of `warehouse.yaml`
come back. Sources registered the new way in the meantime need their lines moved to the shared files first
(`repo_check` names each one). No data changes either way.

D36 alone: for each list, join the files of `warehouse/seed_rows/<list>/` into `warehouse/seeds/<list>.csv`
(one header), delete the folder and the model, and move the list's tests back to `seeds/_seeds.yml` (with
`column_types: {factor: "decimal(38,9)"}` for `unit` and every column of `unit_map` as `varchar`).
`seed_rows.rows()` then reads the seed, so its callers do not change. The tables keep their names and rows.

The move of 27 November (the 24 older Gold blocks to their sources' files, `code_text()` in the shared digest):
revert its pull request. A source registered later is unaffected; no data changes; the next build rebuilds every
model once more (the shared digest changes back).

The value-range move of 27 November (the last bounds and the shared model list of `tests/metrics_value_range.sql` to
`macros/value_range/<source>.sql`): revert its pull request, after carrying any later edit of those 23 files into
the test's `values` and `shared_models`. Nothing rebuilds and no data changes.
