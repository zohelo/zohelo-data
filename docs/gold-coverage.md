# Gold coverage: every loaded series in Gold

How every source gets into Gold in full, without an activation list (owner direction O36). It
extends the Gold v1 model of [model.md](model.md): natural string keys, series grain, sources
drilled across through conformed dimensions and never unioned. The storage layout and the run limits are
decision D35 in [decisions.md](decisions.md); the scope is O43; units follow D33.

**100% coverage** means: every loaded Silver series of every source is available in Gold in the
common observation shape (measure, unit, geography, calendar, breakdown, status). KPIs are the
curated layer on top: `kpi.csv`, `kpi_measure.csv`, the `poc_build_<source>` stages, the `fact_*`
tables, the `metrics_*` models and the published layer pick reviewed series; nothing here changes
them. Register and reference sources (GLEIF, MF white list, TERYT, PRG) hold entities, not
observations: for them coverage means every loaded entity is in a Gold dimension or entity table,
keyed by its official identifier, and no observation is invented.

## Sizes the design rests on

Hand activation (`poc_*_blocks()` macros, filters in `poc_src_*.py`) does not scale to the about
15,000 blocks of the three big cube sources. In round numbers (rows with a value, the rows Gold
loads):

| Source | Blocks | Rows with a value | Series | Silver size |
|---|---|---|---|---|
| Eurostat | about 8,200 datasets | about 7,000 M | about 1,000 M | about 8 GB |
| GUS BDL | about 2,250 subgroups | about 460 M (340 M of it gminas) | about 76 M | about 3 GB |
| GUS DBW | 4,903 blocks | about 890 M | not counted (trial sample: one series per 5 rows) | about 2.6 GB |

GUS DBW in Gold: a 52-block trial (52 M rows, #2983) wrote about 7.0 MB per million rows to the observations
and 3.5 MB to the series table, about 9 GB for all of DBW at that rate (the sample is dominated by one gmina
block, so this is an upper estimate).

Eurostat by geography: Poland and its regions about 200 M rows; with the EU aggregates and all
countries about 4,200 M; every geography about 7,000 M. Full Eurostat in Gold is about 22 GB, more
than half of it the series table (annual series are short). The curated `fact_*` tables hold about
2 M rows.

## Decisions

### 1. Scope: every block, every geography the source publishes (decided, O43)

Every loaded series of every source, all geographies, goes to Gold; the storage this needs is
accepted. No geography filter: one rule for all blocks is what removes the hand-picking.

**Load order** (O43): Poland and its regions first, then countries and EU aggregates, then the rest.
A block is built whole, so the order is an order of blocks: first the blocks of Polish sources
and the blocks that hold Polish regions, then the blocks that hold Poland, other countries or the EU
aggregates, last the blocks with neither (other countries' regions only, airport pairs). Within a
group, smaller blocks first, and a group is finished before the next one starts.

GUS BDL is a Polish source, so its three groups are territorial levels: subgroups down to
voivodeships and subregions, then down to powiats, then down to gminas and statistical localities. The group is the lowest
level the subgroup's variables have (`silver.bdl_variables`, read once per run with the lookups);
a subgroup without variable metadata is built with the last group. Nothing else is read for it.

How a block's group is found (#2974): a block whose structure has no geography dimension is in the
last group, from the structure metadata alone. For the other blocks the structure does not help:
the structure messages Eurostat publishes name one `GEO` code list for every dataset, not the codes a
dataset holds. So the builder reads the geography column of the Silver files of the blocks it is about
to build (one column, once per run, at most a tenth of the run's time; nothing is read for a block
that needs no build) and looks each code up in the geography map. A block not read in that time, or
of a source that names no geography column (GUS DBW), is ordered with the countries but counted under
`group not read` in the run's annotation (#3584). The order is a preference, never a filter: every block is loaded.

### 2. One path for every statistical source: per block

Full coverage of every statistical source, big or small, is built per block (D35). The curated
`fact_*` tables stay the reviewed KPI selections under their #822 ceilings; no source is loaded
into them unfiltered. One path keeps one set of rules (whole-block accept or reject, the grain
checked per block, the run limits of D35) instead of a size threshold that a source crosses as it
grows.

A **block** is the unit of rebuild: a Silver entity (Eurostat dataset, BDL subgroup), a group of
entities (DBW: the files of one block), or, for a source whose Silver is a dbt table, the table
itself; a table too large for one block is split by an entity column first.

**A source whose Silver is dbt tables** (#2998, #2943; every per-block source except Eurostat, GUS BDL and GUS
DBW) declares them in its own `ingestion/sources/<source>.yaml` (D34, [source-registration.md](source-registration.md)):

```yaml
gold_observations:
  tables: {knf_banking_series: gold_knf_banking_build}   # Silver table (one block) -> warehouse/entity/<stage>.sql
  geo_map: true          # optional: the source's rows of gold_stage.map_geography decide the areas (lookup geo_map)
  lookups:               # optional: further small tables the stage reads, name: [namespace, table, [columns]]
    indicators: [silver, wgi_indicators, [indicator_code, indicator_name, unit_of_measure]]
  map_model: gold_undata_map                             # optional: codes mapped by rule (UNdata, WHO; section 5)
  map_views: {iso3166_numeric: gold_iso3166_numeric}
  breakdown_dataset: "source_system || ':' || block_id || ':' || split_part(measure_key, ':', 4)"  # optional, below
```

`breakdown_dataset` (optional; docs/model.md "Source-specific dimensions on subject facts", rule 1) names the dataset
of the block's combination dimension when it is finer than the block: a SQL expression over the build stage's
columns, constant within a series, whose value starts with `<source_system>:<block_id>:` (gus_psr2020: the table,
because its one block holds 14 breakdown dimensions and each table at most eight). Combinations, slots (at most eight
per dataset) and members are then per dataset; a value outside the block, or a series whose rows fall in two
datasets, rejects the block. The expression is part of the source's rule (a change rebuilds its blocks). Without it
the dataset is the block.

`warehouse/observations.py` turns it into the builder's entry (`tables` of `SOURCES`); Eurostat, GUS BDL and GUS
DBW keep their entries in that file because they carry code (block functions, a code rewrite). `repo_check` fails
when a source with `gold.observations` in `activities` has no entry, a declared stage file is missing, or a table is
not in the source's `silver:` list. Each table is one block, named after the table, with its own
build stage, because two tables of one source rarely share a shape (UNCTAD's nine tables do, one macro
builds them all, so they share one stage). The block's Silver files are the
table's current data files, taken from the table's file list, so the plan still reads metadata only.
dbt writes new files whenever it rebuilds a table, so the block is rebuilt in Gold whenever the changed-only
build rebuilt its Silver table, also when the rows came out the same (a rebuild after a change of shared
code); for tables of this size that costs one read of the table. A declared table that is missing or holds
no file stops the run: that is a fault of the build, never a block that left the source, and nothing is
removed from Gold for it (with a handful of blocks the removal cap of D35 would not protect them). A model
build of another run replaces a dbt table by drop and rename, so a table not found is read again every
30 s for up to 9 minutes first, as `gold.publish` does (#2834). The
load order needs no read for these sources. Whole tables as blocks hold up to the size one worker builds
alone (WDI: about 9 M rows); a larger table gets an entity column and per-entity Silver files first.

### 3. Layout: seven tables per source and the subject facts, one file per block

| Table | One row is | Columns |
|---|---|---|
| `gold.fact_<subject_area>_<frequency>` (P4, #3665) | series × period | the rows of the block's measures that have a statistical subject area and a fact frequency, in the fact projection of choice 4: `series_key, measure_key, geography_key, date_key, frequency, value, observation_status_key, unit_key, indicator_sk, geography_sk, breakdown_sk, source_sk, unit_sk, source_system, block_id, gold_block, period_label, source_version, raw_sha256` (surrogate keys as `poc_sk` computes them in dbt; `gold_block` = `rule:<source>:<block>`); partitioned by `gold_block`, one file per block and fact, rows ordered by `breakdown_sk, measure_key, geography_key, series_key, date_key`; several sources feed one fact, each in its own partitions |
| `gold.<source>_observations` | series × period | the block's other rows (measure without a subject area, `_U`, or with a subject area that has no fact, or a frequency without one), in the same projection; a table written before P4 keeps its rows of the older 12 columns (the new columns null) until the block is rebuilt |
| `gold.<source>_series` | one time series | as `gold.dim_series`, with `breakdown_sk` for the breakdown and the conformed `sex_key` (P3, #3649), plus `source_version, raw_sha256` (the newest version of the series' rows, and the geography code of its newest period, so a rebuild writes the same file); rows ordered by `breakdown_sk, measure_key, geography_key` and then the rest of `series_key` (its geography part and breakdown text), so the key columns run-length encode (the smallest of the three layouts the P3 PR 4 Dev trial 48340135381 measured, the sort itself costing 1.04 times today's block time (the whole P3 block build is 1.2 to 1.4 times main's: Eurostat 1.22, GUS BDL 1.36, GUS DBW 1.35): Eurostat 3.49 bytes per row against 10.76 today and 9.96 unordered, GUS BDL 4.56 against 13.34, GUS DBW 10.24 against 18.81); a table written before P3 keeps its `breakdown_json` and `breakdown_label_json` columns (null in rewritten blocks) until P3 PR 5 |
| `gold.<source>_measures` | one measure | as the activated rows of `gold.dim_measure`, plus `unit_name`, unmatched-geography and total-series point counts, and (P4) `indicator_sk, source_sk, unit_sk`, `additivity` with `additivity_basis` (as `dim_indicator` decides: declared in `seed_rows/indicator_additivity`, `unit_rate`, else `unknown`), `domain_key` and `subject_area` (longest `seed_rows/indicator_subject` pattern of the source; `_U` none), which route its rows; the pairs measure → these four values enter the block's recipe |
| `gold.<source>_geography` | block × source geography code | the area the code was mapped to (`_X` unmatched, `_Z` none) and its points |
| `gold.<source>_breakdown` | one breakdown combination of the block | `breakdown_sk` (`poc_sk('breakdown', [source_system, dataset_key, canonical])`, canonical = the pairs sorted by dimension id, `dim=code` joined by `;`, `\`, `;` and `=` escaped), `slot_1_code`/`_label` … `slot_8_*` in the dataset's dimension order (labels only where the build stage gives them: GUS BDL and the sources with `breakdown_label_json`), `sex_key`/`sex_sk`, `age_key`/`age_sk` (`exact` map rows only; `_Z` the block has no such slot or no measure using the combination is broken down by it (keys are per combination, not per series), `_T` the source's total, also for a combination without a pair of a dimension its measure is broken down by in other combinations, `_X` not mapped), `is_total`; rows ordered by the slot codes; never unioned across blocks (readers filter `block_id`) |
| `gold.<source>_breakdown_slot` | block × dataset × slot (the dataset is the block unless the source declares `breakdown_dataset`) | the dimension id, its name where the source has one (GUS DBW), the conformed dimension it is promoted to |
| `gold.<source>_breakdown_member` | block × dataset × dimension × code | `member_sk`, the label (build stage, Eurostat code lists, DBW dictionary), `is_total`, `promoted_to`, and the code's row of `map_sex`/`map_age` as it stands (`conformed_key`, `match_type`, every match type) |

Each table is partitioned by `block_id` and holds exactly one Parquet file per block
(`04_gold/<source>/<table>/<block>/<recipe>.<content>.parquet`), the layout Silver uses for the big
sources (design #875). `<recipe>` names what the file was made from (decision 4); `<content>` is a
digest of the file's own bytes. **A Gold file is never replaced:** an upload writes a new key or finds
the same bytes under the key and keeps them; other bytes under an existing key stop the run, because a
table may point to that object. The tables are committed separately (the subject facts and the other tables side by side,
`_measures` last) and a block counts as built only when all of them hold one recipe, so a run that stops between the commits
rebuilds the block next time under new keys or the same bytes. A superseded file stays as an
unreferenced object until Ops `orphan_files` removes it.

**Reads are the cost, not storage** (R2 bills read requests, Class B, far above stored bytes). A run
decides what to build from Iceberg metadata only (file lists and table properties), never by
listing or opening data files; it reads a block's Silver and Gold files only when it rebuilds that
block, reads the source's small lookups once per run, and reads `gold.<source>_geography` only when
the geography map changed. One file per block and table keeps a rebuild or a block query at one
object per table. A source may have a block's Silver files downloaded once per rebuild
(`local_input`, GUS BDL), so the steps of its build stage do not each read them from storage.

- **Per source, not one table:** sources are drilled across, never unioned; a query for one block
  reads one file.
- **Not per frequency:** `frequency` is a column and part of the measure key (decision 6).
- **Not per domain:** a block's domain is catalogue data (`dim_dataset`) and changes without the data.
- **Dimensions are shared, not copied:** `geography_key`, `date_key`, `observation_status_key` and
  `sex_key` join `dim_geography`, `dim_calendar`, `dim_observation_status` and `sex`.
- **Units (D33):** facts keep the published value and unit; nothing is converted in these tables.
  The conformed unit of a source code comes from `unit_map.csv` through `dim_unit`; a value is
  rescaled only in the KPI layer. A `measure_key_pattern` meant for rule keys allows the
  `@<frequency>` ending.

A source's build stage turns its Silver rows into the 21-column common observation shape of
`poc_build_nbp.sql`; projections, the same SQL for every source, make the tables
(`warehouse/entity/gold_*.sql` and the builder `warehouse/observations.py`, added with #2831). The three breakdown
tables come from the block's combinations (`gold_breakdown_combinations.sql`, one row per distinct breakdown, a local
file of the block), never from another block: no table unions them across datasets (#3649).

### 4. Incremental by block; the grain is checked on every block

A block's recipe is a digest of what its files were made from: the names of its Silver files (they
carry the Landing SHA-256 and the Silver model), the Gold SQL of the source, and the mapping of the
geography codes and of the promoted breakdown codes (`map_sex`, `map_age`) **that block holds**. A run builds only blocks whose recipe changed:

| What changed | What is rebuilt |
|---|---|
| A block's source version | that block (the daily load) |
| A row of `gold_stage.map_geography` | the blocks holding that code, found in `gold.<source>_geography`, which is read only when the map changed |
| A row of `gold_stage.map_sex` or `map_age` | the blocks holding that code (or a code of that dimension), found in `gold.<source>_breakdown_member`, which is read only when the maps changed |
| The Gold SQL of the source (a rule) | every block of the source, over several resumable runs; Gold stays readable block by block meanwhile |
| A block left Silver | it is removed from Gold, within the removal cap of D35 |

This is the refresh policy the big sources already declare (`refresh: {mode: incremental, unit: …}`,
#875, D32). The limits that replace the #822 row ceilings for these tables (run budget, memory per
block, removal cap, whole-block accept or reject) are D35.

**Grain.** Every block is checked before it is accepted: one row per `series_key × date_key`, the
grouping of `tests/fact_grain.sql`. `measure_key` starts with the source and the block, so a
duplicate can only occur inside one block, and the per-block check covers the whole table: no
table-wide grain test runs. A block that breaks the grain is rejected whole and recorded in
`gold.observations_rejected` with the reason; Gold keeps the block's previous version, if it has
one. It is retried when its recipe changes.

### 5. Measure keys by rule

`measure_key = <source>:<block>:<unit>[:<measure codes>]@<frequency>`.

Each source's rule is in its own file, `docs/sources/<source_system>.md`, section "Gold by rule": which of its
dimensions define the measure and which are breakdowns, the unit, the frequency, how its areas map, and the cells
that are not loaded or load with a status. A source that gains a per-block Gold load writes that section in its
own file, not here (D34, [source-registration.md](source-registration.md)).

The rule is code: changing it changes every recipe of the source. Rule keys differ from the curated
hand-made keys (`eurostat:UNE_RT_M:PC_ACT:TOTAL` curated, `eurostat:UNE_RT_M:PC_ACT:SA@M` by rule).
The curated build stages keep writing their hand keys, so nothing published is renamed. Moving a
`kpi_measure.csv` pattern to a rule key is a separate decision per KPI (rule 7 of the adapter rules).

**Totals.** `is_total` is true when every breakdown dimension of the series holds its total code:
`TOTAL`, `T` or `_T` when the block has one for that dimension, or the only code when the dimension
has one code. On a sample about half of the open Eurostat dimensions have such a code; the misses
are mostly ranges that are the total in effect (`age` `Y15-74`, `nace_r2` `B-S`). So `is_total` is a
convenience, never a filter a KPI depends on: a KPI names its codes in `kpi_measure.csv`.

**Cells that are not plain observed values** (lesson of 11 Nov: a flagged zero is not a value). The
rule-based build stages apply the rules the curated stages already apply; each source's are in its "Gold by
rule" section.

### 6. Frequency is part of the measure key; S and W have their own frequency

`series_key` (`measure_key|geography_key|breakdown_json`) has no frequency, and `date_key` is the
first day of the period, so the annual and the first-quarter row of one measure would share a key
(lesson of 11 Nov). The frequency is therefore always the last part of the key (`@A`, `@Q`, `@M`),
not only where a block needs it: a key must not change when a dataset gains a second frequency.

Half-yearly and weekly periods are loaded with their own frequency (`S`: 1 January and 1 July; `W`:
the ISO week's Monday) and never folded into another frequency (D35). For the curated facts another
rule holds: they exist for A, Q, M and D, and a source with S or W periods needs a new fact model
before they enter `fact_*`. Periods the
calendar cannot place (Eurostat frequency `NAP`) are not loaded and are counted as explained
exclusions (decision 10).

A period that is not one plain month, quarter, half-year or calendar year is its own measure, never a
breakdown and never folded into the plain frequency (D45): its kind goes into the measure codes before
`@<frequency>`. `YTD` (from January, the first quarter or the first half-year to the named month, quarter or
half-year; M, Q or S, on the first day of the closing period), `3Y` (three-year data; A) and `Y<MM>` (a
full year that starts in month MM; A), the last two on 1 January of the year the source gives. Values stay
as published: a year to date is never differenced into months. First used by GUS DBW; GUS BDL since D48
(`styczeń-<month>` and `1-3 kwartały` as `YTD`, `pierwsze` and `drugie półrocze` as plain half-years).

### 7. Labels from the Silver dictionaries

Names come from the source's own dictionaries (Eurostat: `eurostat_dataflows`, `eurostat_dimensions`,
`eurostat_codes`; BDL: `bdl_variables`; DBW: the block's files of `bronze.dbw_dictionary_items`). `measure_name` = block name, unit
name and the names of the measure codes, stored once per measure. Names of breakdown codes are
**not** stored per row or per series (about 1,000 M Eurostat series): `breakdown_label_json` stays
empty for these sources, as in the curated `poc_build_eurostat`, and the names are in one small table
per block, `gold.<source>_breakdown_member` (P3, #3649). A name that changes without a new data version is picked up at the
block's next rebuild.

### 8. Quality gates

| Gate | Where |
|---|---|
| Grain `series_key × date_key` | every block, before upload |
| Keys not null (`measure_key, geography_key, date_key, frequency, value`) | every block, same pass |
| Series and measures unique; points add up to the fact rows | every block, same pass |
| One source code maps to one area | every block (`gold.<source>_geography`) |
| One `breakdown_sk` per breakdown (the key as fine as `series_key`); no pair without code or dimension id, no dimension twice in one breakdown, at most eight dimensions | every block (`gold_breakdown_combinations.sql`) |
| Completeness Gold against Silver (blocks holding the expected recipe, rejected, to build) | the builder's check, file lists only |
| Unmatched geography (`_X`) | per block and code in `gold.<source>_geography`; the source code stays in the key |
| Rows against Silver | each run's summary: Silver rows, Gold rows, rows not loaded with the reason |

dbt tests do not run on these tables. A new check that would reject blocks already in Gold is first
run as a Dev trial with the failing blocks annotated (D29).

### 9. What the portals can query

- **data.zohelo.com** reads Iceberg tables: the tables of a source are queryable as they are;
  `gold.<source>_measures` is the entry point and a block filter reads one file.
- **zohelo-bi** reads the published layer, which carries KPIs only (O37). A catalogue of non-KPI
  measures is a contract change (open decision 1).
- **KPIs** stay curated. Once a source is fully in these tables, its `poc_build_<source>` stage may
  read the block files instead of Silver, still writing the hand keys.

### 10. Coverage metric

Per source, one number the portal can show:

**coverage = series in Gold ÷ (loaded series − series excluded by a stated rule)**

- A **loaded series** is a distinct series identity of the source's Silver with at least one value
  (Eurostat: frequency × unit × geography × breakdown codes; BDL: unit × variable; DBW: block ×
  presentation × positions; a flat Silver table: its key columns without the period). A series with
  only rows without a value was never loaded.
- An **explained exclusion** is a series not loaded by a stated rule: a period the calendar cannot
  place, a cell rule of decision 5. Each is counted per block with its reason and shown next to the
  number. So 100% is reachable and never hides a loss: anything not in Gold is either in the
  denominator or listed as an exclusion.
- 100% is reached when every loaded block is in Gold and the series in Gold equal the denominator. A
  rejected block, or one waiting for a run long enough to build it, keeps the source below 100% and
  says why. Unmatched geography (`_X`) does not lower coverage (the series is in Gold with its
  source code) and is reported next to it.
- `gold.coverage` (one row per block a source publishes) gains `silver_series`, `gold_series`,
  `gold_rows`, `excluded_series` and `gold_status` (`in gold` / `rejected` / `to build` /
  `not modelled`), filled from each block's build; `gold_stage.build_check` gains a per-source summary row.
  Not built yet.
- Until then every run of `gold.observations` ends with the annotation `<source> gold coverage`, made
  from the tables' file lists only: blocks in Gold over blocks in Silver, series in Gold (the rows of
  the series files) over loaded series, and the share of Silver rows whose block is in Gold. A block in
  Gold is accepted whole, so its loaded series are its Gold series. The loaded series of a block that
  waits or is rejected are not known before its first build: they are estimated from its Silver rows at
  the ratio of the blocks in Gold, and `loaded_series_estimated` says how many of the denominator are
  such an estimate (0 = the number is exact). Excluded series are not counted yet.
- A block that builds no row because every Silver row with a value sits on a period the calendar cannot
  place (Eurostat `NAP`) is recorded in `gold.observations_rejected` under its rejection key with an error
  starting `excluded: ` (reason, rows with a value; a new Silver version, rule or map checks it again), and is
  reported as `blocks_excluded` with `excluded_rows`, apart from `rejected` and outside `blocks_not_in_gold`, the
  estimate and the Silver row share; a block recorded before with the plain 0-row error is checked once more (#3689).

### 11. Running in production

The Pipeline activity `gold.observations` (authorized per source in its `activities:`) runs the
builder for the source; [operating.md](operating.md) has the run rules. It is the last step of the
platform's weekly run (`silver/gold: build models, then gold observations`, Sunday 09:41 UTC, O46; one job per
source, after the model build, the publish and the index), so a new block version reaches Gold by the next Sunday
(#3133: source runs end with Bronze or Silver), and it is the source's own run `gold: observations` for a first load or a catch-up.

- **Budget and resuming.** A run builds within its time budget (300 minutes of a 350-minute job),
  commits finished blocks every 200 blocks or 10 minutes, and ends green with a warning when blocks
  are left; the next run plans from the tables' file lists and continues. Failed blocks and a refused
  removal end the run red.
- **The first load is started by hand.** A run without a filter only continues: when Gold holds no
  block of the source it builds nothing and says so. A filter starts it: `*` for every block, or
  block ids and globs for some. Scheduled runs have no filter, so merging the authorization starts
  nothing.

### 12. The finest detail of the publisher

Every source with statistics is loaded at the finest detail its publisher gives, in four directions: area, period,
sex and age. The list is `warehouse/observations_parts/detail.yaml`, one entry per source;
`python -m warehouse.observations_parts.detail` prints it. A coarser way needs a reason, and the check of a pull
request refuses an entry without one. These are loaded more coarsely than the publisher offers:

| Source | Direction | Loaded | Offered | Why | What is lost |
|---|---|---|---|---|---|
| `entsog` | period | day | hour | only the daily flows are asked for (docs/sources/entsog.md, Left out) | the course of a day |
| `gddkia_gpr` | area | voivodeship | road section | the area of a value is a unit of the country, and a road section is none | the traffic on a single section; it is in the clean table |
| `gus_dbw` | area | powiat | gmina | the publisher gives gminas and towns by name without a code, so they stay without an area | the area of every value for a gmina, a town or a district; the value itself is kept |
| `kgpsp_interventions` | area | voivodeship | gmina | the files up to 2022 are read by voivodeship, so the series stay the same | the numbers of powiats and gminas; the gmina rows from 2023 are in the clean table |
| `mf_jst_budgets` | area | country | single local government | only the summaries by type of unit are loaded, not the reports of single units (Rb27S, Rb28S, RbNDS and others) | the budget of a single gmina, powiat or voivodeship |
| `nfz_services` | age | none | age groups | the tables by age are not loaded, because each costs one more request per service and year | the age of the patients |
| `nfz_services` | sex | none | women and men | the tables by sex are not loaded, because each costs one more request per service and year | which part of the services went to women and which to men |
| `pkw` | area | gmina | polling district | about 31,000 rows per election below the finest area of Gold | the result of a single polling district |

## Rules for a source's adapter

A source needs one small rule file: its build stage, SQL that turns all its Silver rows with a value
into the common observation shape, with no block list and no sample filter, plus one entry in the
builder (Silver table, how entities group into blocks, lookup tables). It states the source's rules
and nothing else. Everything after the build stage is shared.

1. The denominator is counted first: Silver tables, rows with a value, loaded series.
2. The block is the Silver entity, a group of entities, or the Silver table; it is recorded in the
   source YAML `refresh`.
3. The build stage covers **all** Silver tables and series of the source; one measure rule per
   table; periods other than A, S, Q, M, W, D are excluded and counted, never folded. The curated
   `poc_build_<source>` stays for the KPIs.
4. Every geography code is mapped by code in the source's `poc_geography__<source>()`
   ([source-registration.md](source-registration.md), D34; an official correspondence table where
   codes differ; names only as a reported fallback). When it reads the source's own Silver table, it
   reads it through `poc_optional_ref('<model>', '<column>:<type>, …')`: a plain `ref()`
   makes the map and every block wait for the source's first load (#2903), and the map lists that
   table in its config meta `optional_parents`. The source's per-block Gold tables and
   `gold.observations_rejected` are declared in its own source YAML `gold:` (D34); `repo_check` fails
   when a source authorized for `gold.observations` does not declare them.
5. Units follow D33: each unit is a `unit.csv` row with `base_unit_key` and `factor`, each source
   code a `unit_map.csv` row; an unmapped code stays as published and is reported.
6. A Dev trial into `zz_dev_<topic>` shows the grain empty, coverage 100% or each missing series
   explained, rows against Silver, build time and size.
7. Existing `kpi_measure.csv` patterns match exactly the series they matched before; published KPIs
   keep their keys and their first source.
8. A register source puts every loaded entity in its Gold dimension or entity table, keyed by the
   official identifier; the metric counts entities.

## Open decisions

| # | Question | Proposal | Who |
|---|---|---|---|
| 1 | Non-KPI measures in zohelo-bi | An additive published v2 catalogue, `catalog/measures_<source>.parquet` from `gold.<source>_measures`; decide once one source is fully loaded | owner |
| 2 | Names of breakdown codes | One small table per block (`gold.<source>_codes`: dimension, code, name, total code) before the portal shows these tables | architect |
| 3 | Eurostat codes of Polish NUTS regions | Decided, D47: every Polish code by code through seed `nuts_pl`; current NUTS 3 to its podregion `BDL:<id>`, every older code (NUTS 2013 and earlier) its own area `NUTS:<code>`, linked to today's areas by attributes only, never restated | – |
| 4 | The series table is more than half of the bytes | Keep it for the first load; then decide whether series attributes move onto the fact for annual blocks | architect |
| 5 | GUS DBW cumulative periods ("dane narastające"), three-year data and years that are not calendar years | Decided, D45: each period kind is its own measure (`YTD`, `3Y`, `Y<MM>` before `@<frequency>`; decision 6). Still not loaded: cumulative periods that start in July and part-years worded as annual (2 and 2 blocks, about 2,400 rows) | – |
| 6 | GUS DBW names powiaty, gminas and countries without a code | Powiaty decided, D46: names generated from `dim_geography`, one name = one unit, ten shared names by position id (seed `dbw_area`). Still `_X` with the code kept: gminas, towns and districts (bare names, 435 of them with two or more position ids; a GUS correspondence of position ids to TERYT, or a rule from the positions' order, is the proposal) and countries (seed `country_name_pl.csv` once the source of Polish country names is chosen: KSNG or CLDR, owner question) | architect |
