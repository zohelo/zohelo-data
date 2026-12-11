# Dimensional model

How Gold is modelled (owner decisions, 13 October 2026). Dimension definitions live as
code in [warehouse/dimensions/](../warehouse/dimensions/README.md), one YAML file per
dimension, with the source mappings and a coverage table over the 182-source inventory.
The dbt project in `warehouse/models/` builds Silver and Gold (Pipeline `platform`,
"silver/gold: build models"); sources not yet modelled are in Bronze only.

## Target model (8 Dec 2026)

Owner decisions O53 to O60 and the target model D50 ([decisions.md](decisions.md), #3604). They replace the Gold
shape described under "Built" below, which stays in production until the migration at the end of this section
retires it piece by piece. `ops/repo_check.py` (`gold shape`) already fails a new model of a retired shape:
a `poc_metrics_*` model, a generic `fact_<frequency>` model, a copy of a table for another source, city or variant,
a Gold entity table without an official-identifier column, (P3) a Gold model that names
`breakdown_json` or `breakdown_label_json`, and (D55) a Gold table of none of the four table types below; the
models of 8 Dec (D55: 10 Dec) are listed in `ops/gold_shape.yaml` and only leave that list.

**Shape.** Gold is a Kimball dimensional model (O53): one fact table per subject area and frequency
(`fact_<subject>_<frequency>`, O54), each with one declared grain and one fact type, and shared (conformed)
dimensions that the facts of different subject areas are drilled across through. KPIs are measures of the semantic
layer (`warehouse/semantic_models/`) over those facts; there are no `metrics_<kpi>` tables and no copy that
replaces them (O55). Published files are exported from the facts and dimensions. The namespace `gold` holds only
facts, dimensions and bridges; staging (`build_*`, `src_*`, the checks) goes to `gold_stage`, the catalogue tables
later to `meta` (O57). Inmon's properties hold throughout: subject-oriented, integrated, time-variant,
non-volatile; there is no normalised layer between Silver and Gold (O60).

### Gold structure and naming (D55, 10 Dec 2026)

Owner-approved spec #3674. Every table in the namespace `gold` is one of four types, named by its convention and
declared in its properties file; a source whose data fits none of them waits in Silver. There are no other Gold
tables.

| Type | What it is | Name | Built by |
|---|---|---|---|
| Fact | measurements or events at one declared grain | `fact_<subject>_<frequency>` (statistical), `fact_<subject>` (event, snapshot), `fact_<subject>_<part>[_<frequency>]` (an approved split) | per-block writer (`observations.py`) or dbt |
| Conformed dimension | one list shared by several sources or subject areas | `dim_<name>`, name from `conformed_dimensions` in `ops/gold_shape.yaml` | dbt |
| Source-specific dimension | a code list, breakdown or entity only one source has (Eurostat `indic_*`, BDL n1–n5, NBP rate type, CEZ pharmacies, monuments); expected, not an exception (O56) | `dim_<source>_<name>`; per-block sources the fixed family `<source>_series`, `_measures`, `_geography`, `_breakdown`, `_breakdown_slot`, `_breakdown_member` | dbt; the per-block writer for the family |
| Bridge | many-to-many between a fact or dimension and a dimension (KPI ↔ measure, notice ↔ CPV, geography neighbours) | `bridge_<from>_<to>` | dbt |

Transitional, not a type (owner change, 10 Dec): `<source>_observations`, the per-block rows of measures without a
statistical subject area (O56). Since #3671 every measure has one; once P4's writer has moved the rows into the
subject facts these tables must be empty, and the name leaves the spec, the writer and the guard.

Not in `gold`: build stages, checks and `src_*` (`gold_stage`); catalogue tables and code lists (`meta`, O57, P6).
Every Gold model declares `meta: {table_type: fact | conformed_dimension | source_dimension | bridge}`; a fact also
`grain` and `fact_type` (below, "Grain and fact type"); a dimension its `<dim>_sk` and the special members `_T`, `_Z`,
`_U` (`_X` where codes are matched). A source-specific code becomes conformed by a mapping row
(`seed_rows/map_<dim>/`), never by copying the column; the source code stays on its own dimension.

**Split rule.** One fact per subject area and frequency (O54). A subject area splits only for a different grain
(`fact_parliament_voting_member`), a different fact type (`fact_parliament_voting_sitting`, factless), size (one
table would exceed what one runner writes or reads, measured in a Dev trial; e.g. a Eurostat-only part) or a
licence that cannot be filtered by row. Each split is a row of `seeds/fact_part.csv` (`subject_area, part, reason,
grain, decided`); the part is a noun of that seed. Facts of one subject area share all their conformed dimensions.

**Naming.** Lower snake case, English, singular nouns; `<source>` is the `source_system`, `<subject>` a row of
`seeds/subject_area.csv`; frequency words `annual, semiannual, quarterly, monthly, weekly, daily, hourly`. Keys:
`<dim>_sk` (BIGINT, `poc_sk`), natural key `<dim>_key`, dates `date_key`, role-playing `<role>_<dim>_sk`
(`partner_geography_sk`, `publication_date_key`); degenerate ids keep the issuer's name (`notice_number`, `eli_id`).
No city, variant or source copies of one table. The prefix `poc_` is retired; the `poc_*` models are renamed in P6.
A new subject area or conformed dimension is an orchestrator decision recorded in [decisions.md](decisions.md) and
the bus matrix; the owner is told, not asked, unless it changes a published file.

**Onboarding a source.** For each Silver table, in this order:

1. Statistical series (a value per indicator, area and period): measures in `dim_indicator` / `<source>_measures`
   with a subject area (`seed_rows/indicator_subject/<source>.csv`), conformed breakdowns mapped
   (`seed_rows/map_<dim>/<source>.csv`), the rest in the combination dimension (at most eight breakdown dimensions
   per dataset, else a finer `breakdown_dataset`); rows land in `fact_<subject>_<frequency>`.
2. Events (votes, notices, filings, decisions): rows of the event fact of that process; a new process is first a
   new `subject_area.csv` row (kind event).
3. Registers and entities: attributes of `dim_organisation`, `dim_person`, `dim_document` or `dim_geography` keyed
   by the official identifier, or `dim_<source>_<entity>` declaring its official identifier.
4. Fits none: the table stays in Silver, listed as "waiting for modelling" in the tracker with the reason, and the
   Gold thread models it (e.g. `gus_psr2020`). It never gets a side table in `gold`.

**Enforcement** (`repo_check` `gold shape`, lists in `ops/gold_shape.yaml`): every `models/gold/**.sql` model, by
its alias or file name, matches a type and declares it (rules `untyped`, `table_type`; facts `subject_facts`: subject
in `subject_area.csv`, part in `fact_part.csv`, `grain`, `fact_type` the subject's or, for a fact-type split, another);
its file name does not start with `poc_`; `dim_<source>_*` names an `ingestion/sources/<source>.yaml`; the
per-block writer's tables (`observations.py` `TABLES`) are of the fixed family and its subject facts
`fact_<statistical subject>_<frequency>`; every `gold.*` entry of a source's `gold:` list is of a type, the
source's own per-block family or a `models/gold` model (rule `gold_lists`); `fact_part.csv` rows name a subject area.
The tables of 10 Dec that fit no type are under `grandfathered.untyped` and `gold_lists`, each with its target and
phase; a name that is not on the base branch's list fails, so the lists only shrink (in a pull request's check a base
that cannot be read fails too). Seeds (`warehouse/seeds/`, code lists that build into `gold`) are listed under
`grandfathered.seeds` with their target (`meta` or `gold_stage`, P6); a new seed fails. A model's table name is its
`alias` (the SQL's `config()` first, then the properties file, as dbt resolves it), else its file name; Python models count as models. Still to build: the check that every `<source>_observations`
holds 0 rows after P4's catch-up (`observations.py`, `ops/gold_keys.py`).

| Grandfathered today | Target | Phase |
|---|---|---|
| `parliament_sejm_votings`, `senate_votes`, `parliament_sejm_sitting_days`, `senate_sitting_days` | `fact_parliament_voting`, `_voting_member`, `_voting_sitting` | P5 |
| `parliament_sejm_mps` | `dim_person` | P5 |
| `legal_acts`, `government_drafts`, `parliament_sejm_prints` | `fact_legislation_act`, `dim_document` | P5 |
| `ted_notice`, `uzp_bzp_notice` | `fact_procurement_notice` | P5 |
| `filing_gpw_ebi`, `filing_knf_espi`, `esef_filing`, `esef_financial_fact` | `fact_regulatory_filing`, `_item` | P5 |
| `krs_entity`, `knf_supervised_entity`, `esef_issuer`, `company_uk_poland_origin`, `institution_openalex`, `radon_institution`, `rspo_institution` | `dim_organisation` (roles as attributes) | P5 |
| `uokik_decision`, `knf_warning`, `pkw_elections`, `sdds_release` | event facts (new subject rows) or `meta` | P5 |
| `transit_stops_gtfs_<city>`, `transit_routes_gtfs_<city>` (8) | `dim_transit_stop`, `dim_transit_route` | P5 |
| `cez_*`, `nfz_contracts_*`, `nid_monument_register`, `pig_*`, `wody_polskie_*`, `gddkia_mop_rest_area`, `poc_dim_protected_area`, `radon_study_programme`, `open_data_datasets_pl` | `dim_<source>_<entity>` | P5 |
| `geo_unit`, `teryt_locality`, `prng_object`, `geo_unit_wikidata`, `geo_neighbour` | `dim_geography` attributes, `bridge_geography_neighbour` | P6 |
| `poc_dim_*` | `dim_*` renamed (`poc_dim_measure` into `dim_indicator`; frequency, observation status, concept, series and the dbt sources' breakdown tables by architect decision) | P6 |
| `poc_measure_*`, `dim_dataset`, `dim_dimension`, `kpi_dimension`, the code lists of `models/gold/seed_rows/`; `gold.observations_rejected`, `gold.dbw_area` in `gold:` lists | `meta` (or `gold_stage`) | P6 |
| `topic_matches`, `topic_daily`, `topic_rank`, `topic_quality` (O32) | by architect decision | P6 |

### Bus matrix

Rows are the subject areas (the statistical ones name the `domain_key`s of `seeds/domain.csv` they cover; their CSA codes are in that seed), columns the
conformed dimensions. ● the fact carries the dimension's key; ○ the key where the source publishes the breakdown,
the `_T`/`_Z` member otherwise; blank: not a dimension of that fact. Geography, calendar, source, unit and indicator
are on every statistical fact.

| Subject area (domains) | Frequencies | geo | cal | src | unit | ind | sex | age | NACE/PKD | ISCED | ISCO | ICD | COICOP | COFOG/ESA | s.a. + price base | org | person | doc | Source-specific (one breakdown key) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| labour_market (`labour.employment`, `labour.wages`) | M, Q, A | ● | ● | ● | ● | ● | ○ | ○ | ○ | ○ | ○ | | | | ○ | | | | Eurostat `lfs*`/`une*`, BDL n1–n5, MRPiPS, ZUS, ILOSTAT |
| prices (`economy.prices`) | M, A | ● | ● | ● | ● | ● | | | ○ | | | | ○ | | ○ | | | | Eurostat `prc_*`, BDL, NBP prices, URE |
| national_accounts (`economy.national_accounts`, `economy.investment`) | Q, A | ● | ● | ● | ● | ● | | | ○ | | | | ○ | ○ | ● | | | | Eurostat `nama_*`, OECD, WDI, UNdata |
| public_finance (`finance.public_finance`, `finance.local_government`) | M, Q, A | ● | ● | ● | ● | ● | | | | | | | | ● | | ○ | | | MF budget and debt, JST budgets, Eurostat `gov_*` |
| population (`population`) | M, A | ● | ● | ● | ● | ● | ○ | ○ | | ○ | | | | | | | | | Eurostat `demo_*`, BDL, UN WPP, UNHCR |
| health (`health`) | W, A | ● | ● | ● | ● | ● | ○ | ○ | | | | ○ | | | | ○ | | | WHO, GUS health, PZH, NFZ, CEZ |
| education (`education`) | A | ● | ● | ● | ● | ● | ○ | ○ | | ● | | | | | | ○ | | | UIS, EdStats, CIE SIO, RAD-on, exam results |
| energy_environment (`environment`, `environment.energy`) | H, D, M, A | ● | ● | ● | ● | ● | | | ○ | | | | | | | ○ | | | Eurostat `nrg_*`/`env_*`, GIOŚ, EEA, IRENA, ERA5, PSE |
| enterprises (`business`) | M, Q, A | ● | ● | ● | ● | ● | | | ● | | | | | | ○ | ○ | | | size class, legal form; Eurostat `sbs_*`, BDL, GLEIF, KRS counts, CEIDG counts |
| external_financial (`economy.trade_bop`, `finance.money_banking`, `finance.fx_gold`) | D, M, Q, A | ● | ● | ● | ● | ● | | | | | | | | ○ | ○ | | | | partner area (geography as a role), NBP rate type, BoP item; NBP, ECB, BIS, IMF, Eurostat `bop_*` |
| parliament_voting | event | | ● | ● | | | | | | | | | | | | ○ | ● | ● | voting kind, club |
| legislation_act | event | | ● | ● | | | | | | | | | | | | ● | | ● | act type, procedure stage |
| procurement_notice | event | ● | ● | ● | ● | | | | | | | | | | | ● | | ● | CPV, procedure type |
| regulatory_filing | event | | ● | ● | | | | | | | | | | | | ● | | ● | report type, XBRL concept |
| organisation_snapshot | D, M | ● | ● | ● | | | | | ● | | | | | ○ | | ● | | | register status, legal form |

### Grain and fact type

| Fact table | Fact type | Declared grain (one row per) |
|---|---|---|
| `fact_<statistical subject>_<frequency>` (the first ten rows) | periodic snapshot | indicator × geography × period × the conformed members it carries × source breakdown (`breakdown_sk`) × source; additive only where `dim_indicator` says so; `series_key` × `date_key` stays unique |
| `fact_parliament_voting` | transaction | one voting of one sitting (counts by vote); `fact_parliament_voting_member` one member × one voting; sitting days are a factless fact `fact_parliament_voting_sitting` (chamber × day) |
| `fact_legislation_act` | accumulating snapshot | one legislative procedure, with milestone dates as calendar roles (draft, print, vote, publication, entry into force) |
| `fact_procurement_notice` | transaction | one published notice (TED publication number, BZP notice number) |
| `fact_regulatory_filing` | transaction | one filing (ESPI/EBI report, ESEF filing); `fact_regulatory_filing_item` one reported value of one filing |
| `fact_organisation_snapshot` | periodic snapshot | organisation (or, where only counts are allowed, geography × class) × snapshot date |

Grain is declared in the model's properties file (`meta: {grain: [...], fact_type: ...}`) and tested
(`tests/fact_grain.sql` pattern). Facts of different subject areas are never unioned; they are drilled across.

### Keys, special members and history

- Every dimension has a hash surrogate key `<dim>_sk` (BIGINT, the first 64 bits of md5 of the dimension name
  and the natural-key parts joined by `|`, one shared macro), with a collision test per table. The natural key
  stays an attribute under its present name (`geography_key`, `measure_key`, `series_key`, …), so no published
  value changes meaning; the published `series_key` values do not change (O58). `dim_calendar` keeps the date as
  its key (`date_key`).
- Every conformed dimension has the special members `_T` total, `_Z` not applicable and `_U` unknown (above,
  "Special members"); a fact key is never NULL. A fact row whose member has not arrived yet gets an inferred
  member (`is_inferred`), completed in place when the member arrives (late-arriving dimension).
- SCD type per attribute (O58). Default per dimension: geography, organisation and person type 2 (validity from
  the register's published dates where they exist — TERYT, KRS, GLEIF, terms of office — else from the first
  build); classifications type 0 per code-list version (a new version is a new member, correspondence bridges
  between versions); indicator, source and source-specific labels type 1; document type 0 with type-1 status
  attributes; unit and calendar type 0.
- Role-playing dimensions (calendar as publication / reference / as-of date, geography as reporting and partner
  area), junk dimensions (one breakdown combination per source dataset, below), degenerate dimensions (notice
  number, report id on the event facts) and bridges (multi-valued: CPV codes, ATC codes, categories) follow
  Kimball (O60).
- Natural persons (O59): `dim_person` holds public-office holders only; sole traders stay out of
  `dim_organisation` (CEIDG reaches Gold only as counts); UOKiK parties stay in Bronze.

**Build order of the conformed dimensions:** age, NACE/PKD, COICOP, seasonal adjustment and price base, ISCED,
COFOG/ESA sector, ISCO/ICD. Sex, geography, calendar, source, unit and indicator exist already and are re-keyed in
P2. `dim_indicator` (one row per source measure: concept, unit, frequency, additivity) is completed in P2, before
the subject facts of P4 rely on it for their indicator key and for which measures may be summed; until then
`dim_measure` carries the indicator and the facts of today are not summed across measures.

### Source-specific dimensions on subject facts

A breakdown only one source has (Eurostat `indic_*` and its other dataset dimensions, BDL n1–n5 labels, DBW
positional dimensions, NBP rate type) is a real dimension table keyed from the fact (O56); `breakdown_json` is
retired with no JSON column in its place. Eurostat alone has hundreds of dimension ids, so the fact cannot carry a
key column per possible dimension. Options (the architect's assessment, 8 Dec):

| Option | Shape | Cost and risk |
|---|---|---|
| (a) key slots on the fact | `dim_<source>_<dimension>` tables, `src_dim_1_sk … src_dim_N_sk` on every fact, a map of which dimension each slot holds per dataset | N columns on billions of rows; a dataset with N+1 dimensions changes every fact's schema and forces full rebuilds (against D35/D39); a slot means something different per measure, so BI shows "src_dim_3"; each slot is its own role-playing relationship; promoting a dimension rewrites fact rows |
| (b) one combination ("junk") dimension per source dataset | one `breakdown_sk` on the fact; per source a table with one row per distinct combination of a dataset's codes, slot attributes on the dimension, conformed keys mapped so far as columns | one BIGINT per fact row (compresses well, block files sorted by series); combinations are far fewer than series (geography and measure are not in them); new dimension ids and promotions touch the dimension only |
| (c) bridge only | combination key → bridge → member | many-to-many: Power BI needs bidirectional filters, MetricFlow cannot model it, a filter on two members needs two passes; fine for browsing only |

**Recommendation: (b), with the slots on the dimension rather than the fact, and a member bridge for browsing.**
The facts stay narrow and never change when a source gains a dimension or a dimension is promoted to conformed, so
per-block rebuilds are unaffected; BI users filter plain columns of a one-to-many star dimension. Rules for the
builder (P3):

1. `breakdown_sk` = hash of `source_system | dataset_key | canonical`, where `canonical` is the breakdown pairs
   sorted by dimension id, written `dim=code`, joined by `;`; a dataset without breakdowns has its own "none"
   row. The dataset is the block (`dataset_key` = `<source_system>:<block_id>`) or a part of it the source declares,
   an expression over the common observation columns, constant within a series, whose value starts with
   `<source_system>:<block_id>:`: a dbt source in its registration (`'breakdown_dataset'` in
   `macros/sources/<source>.sql`; un_sdg declares its measure, because its one block holds 40 dimension ids and each
   measure at most eight; #3649, for D53), a per-block (D35) source under `gold_observations:` in its
   `ingestion/sources/<source>.yaml` (`breakdown_dataset`; gus_psr2020 declares its table, because its one block holds
   14 dimension ids and each table at most eight; #3672). The per-block builder rejects a block whose dataset key is
   outside the block or whose series falls in two datasets. `block_id`, the build stage, `dim_measure.dataset_key` and coverage stay
   per block. `series_key` is still built by `poc_series_key()` from the same pairs (the JSON text lives only inside that
   expression); a test rebuilds `series_key` from the dimension and compares, and grain is checked both ways
   (`measure_sk, geography_sk, breakdown_sk, date_key` and `series_key × date_key`).
2. Per source, written only from that source's files (D34): `gold.<source>_breakdown` (one row per combination:
   `breakdown_sk`, `source_system`, `dataset_key` (rule 1), `slot_1_code`/`slot_1_label` … `slot_8_*`, the conformed keys
   mapped so far, `is_total`; `_Z` where the dataset has no such dimension (or, in a table holding several
   indicators, no measure using the combination is broken down by it; keys are set per combination, not per series), `_T` for its total and for a combination
   without a pair of a dimension its measure is broken down by elsewhere in the dataset, `_X` for a code without
   an `exact` row);
   `<source>_breakdown_slot` (`dataset_key`, `slot`, `dimension_id`, `dimension_label`, `promoted_to`);
   `<source>_breakdown_member` (`member_sk`, code, label, total flag, `promoted_to` and the code's map row). The
   member bridge (`breakdown_sk`, `member_sk`) is deferred until a reader needs it. The 47 per-block (D35) sources
   write them per block in `observations.py` (P3 PR 4, #3655), from the block's combinations only (per dataset of the
   block, rule 1; `_breakdown_slot` and `_breakdown_member` keyed by `dataset_key` with the slot or the code): `_breakdown`
   ordered by the slot codes, and `_series` ordered by `breakdown_sk, measure_key, geography_key` and then the rest of `series_key` (its geography part and breakdown text) so the key
   run-length encodes. No table, view or model unions `_breakdown` rows across datasets; readers filter
   `block_id`. The dbt sources get one shared `gold.dim_breakdown` and its companions (P3 PR 3).
3. Slots follow the dataset's own dimension order (the dataset of rule 1, so a declared part numbers its own
   slots): BDL n1–n5 (label as code), DBW its positional dimensions, NBP one slot (rate type). A dataset with more
   than eight breakdown dimensions fails: the per-block build rejects the block (the limit holds per declared
   dataset), and the dbt sources fail `tests/dim_breakdown_slots.sql`. A source whose block exceeds eight declares a finer dataset (rule 1); if a
   declared part exceeds eight, the deferred member bridge is built, the slot columns are not widened (#3649).
4. Withdrawn (architect decision on the start-of-P3 probe, #3649; for D53): `gold.dim_breakdown` is not a view
   over the per-source tables. Eurostat holds 168.9 M combinations across 8,178 datasets (largest 11.1 M), so the
   combination dimension stays per dataset; `gold.dim_breakdown` covers the dbt sources only.
5. Promotion to conformed: a mapping row per source code in `seed_rows/map_<dim>/<source>.csv` (D36: the folder
   is read by a model of the same name, `gold_stage.map_<dim>` in `models/gold_stage/seed_rows/`; the older
   `unit_map` keeps its name) with the columns `source_system`, `source_dimension` (the breakdown's dimension id, so
   a total such as BDL's "ogółem" maps only in the slot that is the dimension; GUS BDL, whose label positions have
   no id, writes `<subgroup>:n<k>`), `source_code`, `<dim>_key`, `match_type` (`exact`, `broader`, `narrower` or `partial`:
   how the source code relates to the conformed member) and `evidence` (where the correspondence is stated: the
   producer's code list, an official correspondence table, or the reviewer's reading), plus a column on the
   source's combination dimension; the source code stays in its slot. Only `exact` rows put the conformed key on
   the combination dimension; the other match types are kept for browsing and never used to sum or restate
   values (D33). A conformed key is copied onto the facts only by a separate decision.
6. An unmatched area (`_X`): `geography_sk` hashes `geography_key` with the source code, so two unmatched codes
   never share a key.

Would change the recommendation: Eurostat combinations in the tens of millions (then per-subject views of
`dim_breakdown` restricted to the combinations each fact uses), or many datasets with more than eight
breakdown dimensions. Both counts are taken at the start of P3 (`gold.eurostat_series` per block; the metabase).

### Migration

| Phase | What | Done when |
|---|---|---|
| P0 | This section, decisions O53–O60 and D50, the `gold shape` guard (#3604) | merged; `repo_check` fails a branch that adds a `poc_metrics_*.sql` |
| P1 | KPIs as measures of the semantic layer over the existing facts and dimensions; published files (v1, v2) exported from facts and dimensions; the 179 `metrics_*` models, their value-range models list and D38 dropped (D51, #3609); no `mart.kpi_observation` or other copy | every published KPI is a semantic-layer measure; v1 and v2 files have the same rows as before the change; no `poc_metrics_*` model; `metrics_models` empty in `ops/gold_shape.yaml` |
| P2 | Namespaces and keys: staging to `gold_stage`; `<dim>_sk` hash keys and `_T`/`_Z`/`_U`/inferred members on the existing dimensions; `dim_indicator` completed from `dim_measure` (concept, unit, frequency, additivity), so the facts of P4 can key and sum by it | `gold` holds only facts, dimensions and bridges; every `series_key` unchanged (compared before and after); every activated measure has one `dim_indicator` row with its additivity. Built 9 Dec 2026 (#3633, D52); done when the 138 old `gold` copies of the staging tables are dropped (owner go-ahead). |
| P3 | Conformed dimensions in the build order above; source-specific combination dimensions (above) replacing `breakdown_json` | no `breakdown_json` column in Gold; promotion maps for sex and age for the sources that have them |
| P4 | Subject-area facts per frequency, fed from the build stages and the D35 per-block tables, in this order: `fact_labour_market_<frequency>`, then `fact_prices_<frequency>`, then the other subject areas of the bus matrix; `fact_<frequency>` retired | the bus matrix rows exist with declared grain and passing grain tests; `frequency_facts` empty |
| P5 | Event facts (`fact_parliament_voting`/`_voting_member`/`_voting_sitting`, `fact_legislation_act`, `fact_procurement_notice`, `fact_regulatory_filing`) and `fact_organisation_snapshot`; entity tables become `dim_organisation` (keyed KRS, then REGON, then NIP; LEI abroad), `dim_person`, `dim_document` (SCD2); `bridge_organisation_identifier` (only the links the registers themselves state, with a conflict table for identifiers two registers link differently) and `bridge_organisation_role`; `dim_transit_stop` and `dim_transit_route` across cities (union of the GTFS feeds); per-source and per-city copies merged | `per_source_copies` and `entity_tables_without_identifier` empty |
| P6 | Catalogue tables to `meta`; `poc_*` models renamed (D55); published contract and readers checked against the new shape (`dim_indicator` already exists from P2) | `ops/gold_shape.yaml` grandfathered lists all empty (`untyped` and `gold_lists` included); `gold` namespace matches the bus matrix |

### Keys and special members (P2, D52)

`<dim>_sk` = `poc_sk('<dim>', [natural key parts])` (`macros/poc_keys.sql`): the first 64 bits of md5 of
`<dim>|<part>|…`, a signed BIGINT; a NULL part gives a NULL key. Never written into a published JSON file.

| Dimension | `_T` | `_Z` | `_U` | Inferred rows (`is_inferred`) |
|---|---|---|---|---|
| geography | yes | yes | yes | no (an unmatched area stays `_X`) |
| sex | yes | yes | yes | a `sex_key` of `dim_series` missing from seed `sex` |
| age (P3) | yes | yes | yes | an `age_key` of `map_age` missing from seed `age` |
| unit | no | yes | yes | no |
| source | no | no | yes | an activated `source_system` missing from seed `source` |
| indicator | no | yes | yes | no |
| frequency, observation status, concept | no | no | no | no |

Sex and age also have `_X` (not mapped, P3 #3649): the source has the slot, but its code has no `exact` row in
`map_<dim>`; `_Z` means the dataset has no such dimension and `_T` is the source's own total. A total over units or
sources is never valid (D33), so those dimensions have no `_T`. A fact computes the key from its natural key and
never joins the dimension for it (P4). `dim_indicator` carries `additivity` (`additive`, `semi_additive_time`,
`non_additive`, `unknown`) from `seed_rows/indicator_additivity/` (longest pattern), else `non_additive` for a rate
unit, else `unknown`. P4 (#3665 choice 1): `dim_indicator` also carries `domain_key` and `subject_area` from
`seed_rows/indicator_subject/` (longest pattern of the measure's source; a tie fails; no row: `_U`, in no subject
fact) and `feed` (`curated`); `seeds/subject_area.csv` lists the subject areas, `seeds/domain.csv` names each
group's, and `repo_check` `gold shape` accepts a Gold fact model only as `fact_<subject_area>_<frequency>` with
`meta: {grain, fact_type}`.

### Open checks

Taken before or at the start of the phase that needs them; none of them changes P0.

- Reconcile this bus matrix with bus matrix v2 of design draft 2 (Claude Doc `ACogpKGt46vjsGZhZLNXxq`).
- ~~The share of source age codes that map `exact` to the conformed age dimension (sizes P3 only).~~ Answered by
  P3 PR 2 (#3652): `age` is an interval dimension with CL_AGE-style keys. Exact: GUS DBW 99.7 % of the series in the
  age dimensions mapped, GUS BDL at least 51 % of the series in the 69 subgroup slots read as age (the rest are GUS's
  economic age groups, kept as broader, narrower or partial rows), Eurostat 534 of the 577 age codes of ESTAT:AGE
  (series counted by PR 4's run summary), dbt sources 50 to 100 % per source.
- ~~The cross-namespace rename in the R2 Data Catalog (P2).~~ Answered by P2 (D52): a table moves by a rebuild into the
  new namespace, not a rename (`changed.py` fingerprints the schema, so a renamed table is rebuilt anyway); history kept
  only in a table (`poc_snapshot_history`) is read from the old copy on the first build.
- Catalogue operation counts of the new tables and keys (#3133).
- Publish export from facts and dimensions within the build time limit (P1).
- The two Eurostat counts of the source-specific design note: distinct breakdown combinations, and datasets with
  more than eight breakdown dimensions (start of P3).

Must not change in any phase: the `series_key` formula, the published v1/v2 file schemas, D33 (values as
published) and the licence gate.

## Built (October 2026)

Gold v1 (cut over 28 Oct 2026, expand/contract D6): the former proof of concept (design draft 2:
series grain, facts by frequency, measure catalogue, concepts; history in
[docs/gold-poc.md](gold-poc.md)) is built from `warehouse/models/gold/` into the namespace
`gold`, and its staging (the build stages, `src_*`, `map_geography`, `prg_address_counts`, `gios_air_verified` and
the checks) from `warehouse/models/gold_stage/` into `gold_stage` (P2 of the Gold redesign, below). Model files keep
the `poc_` prefix; the tables are named by their aliases. The v0
tables and the `poc` namespace stay until the retire Task drops them.

| Gold table | Content |
|---|---|
| `dim_calendar` | calendar 1900–2100 at day grain, ISO weeks, Polish statutory holidays and working days from 1990, period labels and period-start flags; `date_key` is the date (decision D19: no separate `dim_date`) |
| `dim_geography`, `map_geography` (`gold_stage`) | geography keyed by area (`PL`, `TERC:<code>`, `NUTS:<code>`) with each source's codes as attributes and, for Polish units, the TERYT unit type, gmina type digit, ISO 3166-2 (voivodeships) and TERYT state date, the special members `_T`, `_Z`, `_U`, `_X` (`is_special`), `is_inferred` and the surrogate key `geography_sk` (`poc_sk`, `macros/poc_keys.sql`; never published); every source geography code → `geography_key` (TERYT and PRG codes included) |
| `geo_unit`, `geo_neighbour` | from the PRG boundaries (`silver.prg_units`): per unit with a boundary (country, voivodeships, powiats, gminas) the PRG area (the country row includes sea waters, `area_includes_sea`), centroid and neighbour count; contiguity pairs of units of the same level, both directions, with the shared border in km (EPSG:2180) and `rook` / `queen` — the spatial weight matrices of the research kit are pivots of it. The geometry itself stays in Silver (published simplified as `geo/<level>.geojson`) |
| `dim_unit`, `dim_frequency`, `dim_source`, `dim_observation_status`, `dim_sex` | conformed units, frequencies, sources, observation flags and sex (seed `sex`), each with its surrogate key `<dim>_sk` (`poc_sk`; never published), `is_special` and `is_inferred`; special members `_Z`, `_U` (unit), `_U` (source), `_T`, `_Z`, `_U`, `_X` (sex), none for frequency and flags; inferred rows for a source of an activated measure missing from `source.csv` and a `sex_key` of `dim_series` missing from the seed (none expected); `catalog/dim_source.parquet` keeps the seed's rows and columns |
| `dim_age`; `map_sex`, `map_age` (both in `gold_stage`) | age classes (seed `age`, P3, #3649): the half-open interval [`age_from`, `age_to`) in `age_unit` (`Y`, `M`, `D`; `age_to` empty = open-ended), the key derived from the bounds in the CL_AGE style (`Y15T64`, `Y_LT15`, `Y_GE65`, `Y15`; test), overlapping classes (a total over ages only through `_T`), `age_sk`, special members `_T`, `_Z`, `_U`, `_X`; the promotion maps of sex and age (rule 5 above; `seed_rows/map_sex/`, `map_age/`), read by P3's combination dimensions |
| `dim_measure`, `measure_dimensions`, `dim_series` | measure catalogue, the dimensions each measure offers (breakdown members from `dim_breakdown`, time members from `dim_measure.frequencies`), one row per series (measure × geography × breakdown) with `breakdown_sk` and the series' smallest frequency and geography source code (deterministic; a warning test lists measures whose series stand in two frequency facts) |
| `dim_breakdown`, `dim_breakdown_slot`, `dim_breakdown_member` | the source combination dimension of the dbt sources (P3 PR 3, #3659; rules 1–3 and 5 above): one row per distinct breakdown of a dataset (`dataset_key` = `<source_system>:<block_id>`, or the part of the block the source declares, rule 1: un_sdg's `measure_key`; tests `dim_breakdown_dataset_key`, `dim_breakdown_slots`) keyed by `breakdown_sk` (`poc_breakdown_key`, `macros/poc_keys.sql`, the per-block key), codes and labels in `slot_1` … `slot_8` in the dataset's order, `sex_key`/`sex_sk`, `age_key`/`age_sk` (exact map rows; `_Z`, `_T`, `_X` and the per-measure absent rule as the per-block tables), `is_total`; its slots (dimension id, `promoted_to`) and members (`member_sk`, label, the code's map row). Incremental per Gold block (D39), CTEs in `macros/poc_breakdown.sql`; in the semantic layer (`breakdown`, reached from `series`). `kpi.py` assembles the published rows' breakdown text from it |
| `measure_catalog` | `dim_measure` with the bilingual names of `measure_name` (O47; null until a measure is named); the table zohelo-bi's catalogue reads. A leaf: no model reads it, so a names pull request rebuilds only this table and `measure_name` |
| `fact_<subject_area>_<frequency>` (until P4 PR 7, #3665: `fact_annual`, `fact_semiannual`, `fact_quarterly`, `fact_monthly`, `fact_daily`) | observations per series and period of one subject area (the curated KPI selections as the `curated:` blocks of `gold.facts`, the per-block feed as `rule:` blocks, "Bus matrix"; measures without a subject area stay in the per-block tables `<source>_observations` of D35, [gold-coverage.md](gold-coverage.md)); each row carries `gold_block` (`curated:<block model>` or `rule:<source>:<block>`), and each feed replaces only its own blocks' files (`warehouse/facts.py`, `warehouse/observations.py`); dbt only checks them (`gold_external`) |
| `dim_indicator`, `indicator_additivity` | the indicator dimension (P2, #3633): one row per activated measure of `dim_measure` plus `_Z` and `_U` (`is_special`; no `_T`, no inferred rows), with `indicator_sk` and the keys of its source and unit (`source_sk`, `unit_sk`: the `poc_sk` of `dim_source` and `dim_unit`), its names from `measure_name`, its conformed and base unit (`unit_map`, longest pattern, as in `bridge_kpi_measure`), `frequencies` (`\|A\|Q\|`) and `frequency` (the single code, else `_U`), and its `additivity` (`additive` flows, `semi_additive_time` stocks, `non_additive` rates, ratios, indices and prices, `unknown`) with `additivity_basis`: `declared` in the D36 list `warehouse/seed_rows/indicator_additivity/` (longest pattern of the measure's source wins; tie test), else `unit_rate` (a conformed unit with `is_rate` is `non_additive`), else `none` (`unknown`). A sum KPI has no `non_additive` measure (test); the share of `unknown` per source is a warning until P4 declares the rest. Beside `dim_measure`, which zohelo-bi, `ops/measure_names.py` and `kpi.py` read until P6; a leaf |
| `dim_concept`, `bridge_kpi_measure` | cross-source concepts (KPIs; `concept_sk`, no special members); each KPI's measures with the target unit and the pure-scale ratio to it (D33, D51) |
| `src_eurostat`, `src_dbw`, `src_dbw_dictionary`, `build_eurostat`, `build_bdl`, `build_dbw`, `build_wdi`, `build_nbp`, `build_nbp_bop`, `build_nbp_interest_rates`, `build_oecd`, `build_gleif`, `build_mf_biala_lista`, `build_prg`, `build_ids`, `build_bis`, `build_ilostat`, `build_undp_hdr`, `build_undata`, `build_unece` | extraction and build stages per source, in `gold_stage` |
| `build_check`, `grain_check` | per activated block rows, series, unmatched geography; fact grain check (`gold_stage`) |
| `coverage` | one row per block a source publishes (Eurostat dataset, BDL subgroup, DBW file, GLEIF/MF file, OpenData member, Landing entity of NBP/WDI/TERYT/PRG): published and landed version, in Bronze, in Silver, Silver rows, status `loaded` / `loading` / `outdated` / `waiting` / `rejected` / `published without data` / `excluded` / `no longer published` (Eurostat: held, but gone from the inventory). Not dbt: each source's `bronze.verify` replaces its own rows from catalogue and table metadata (`ingestion/common/coverage.py`). `excluded` marks a published block outside the scope (Eurostat Comext datasets, from `_control/eurostat/catalogue.json`, rewritten from the whole inventory by every `landing.inspect` and `landing.extract`). A verify that stops before its checks (no snapshot, no Landing file) leaves the previous rows; `checked_at` shows their age. Tells a block that is not offered apart from a block not loaded yet |

KPIs (MetricFlow): one metric per KPI under `warehouse/semantic_models/kpi/` (generated by `python -m
warehouse.semantic`) on the semantic model of the subject fact of the KPI's subject area (`semantic_models/gold.yml`,
generated, one per fact model of `models/gold/facts/`, materialized `gold_external`: dbt checks the table and never
writes it; P4 PR 6, #3665) and the dimensions of `semantic_models/dimensions.yml`. A metric returns values as
published and filters the total series of the `curated:` blocks; the normalisation to the KPI's unit is
`gold.bridge_kpi_measure.ratio`, applied by `gold.publish` (`warehouse/kpi.py`, which reads the same blocks, D51). A
sum is meaningful only for one source, one unit and one geography level (#2509), and a metric sums only when every
measure of the KPI is declared additive (or a stock, summed over areas only) in `seed_rows/indicator_additivity/`.
A machine-readable catalog of every table, column, test, lineage edge, metric and registry dimension is published after each build (`warehouse/catalog.py`) and shown in the
portal.

## Three kinds of dimensions

| Kind | What it is | Keys and history |
|---|---|---|
| **Conformed** | Shared by all sources; built on an international standard where one exists (SDMX cross-domain code lists, ISO, NUTS, NACE, ISCED, ISCO, COICOP, COFOG, ESA 2010, ICD, CSA). Sources *enrich* it: every attribute records the source that contributed it. | Standard code (+ scheme and version where codes are versioned); correspondence tables between versions |
| **Entity** | Registers of real-world objects: organisations, persons in public roles, securities, markets, institutions, political actors, documents, transport stops and routes, monitoring sites, facilities, addresses, spatial features. | SCD2 (valid_from/valid_to); official identifiers (REGON, NIP, KRS, LEI, ISIN, MIC, RSPO, TERYT, ELI, GTFS ids …) as conformed keys, all of them in one identifier cross-reference with validity and evidence |
| **Source-specific** | Breakdowns only one source has (most Eurostat `indic_*`, BDL n1..n5 labels, DBW positional dimensions, NBP rate type). | Source codes and labels as published; today in `breakdown_json`, in the target model a combination dimension per source dataset (above, "Source-specific dimensions on subject facts") |

**Promotion rule.** When a second source has the same dimension, it is promoted to
conformed: adopt the standard (or the better-documented code list), add a mapping table
per source (`exact|broader|narrower|partial`), keep the source code on the fact, update
the registry. Entity matching uses identifiers or certified mappings only, never names.

## Special members

Every conformed dimension has the SDMX special members **`_T` total** and **`_Z` not
applicable** (plus `_U` unknown where a source can say "unknown"), so facts never carry
NULL keys. A fact that is not broken down by sex points to `sex = _T`; an indicator for
which sex makes no sense points to `_Z`. Source totals (`TOTAL`, `T`, `ogółem`) map to `_T`.

## Fact kinds

| Fact kind | Grain | Examples |
|---|---|---|
| Statistical observation | indicator × geography × period × conformed breakdowns × breakdown set; value, unit, observation status, source version | Eurostat, BDL, DBW, WDI, NBP rates |
| Entity snapshot | entity × as-of date (attribute states, counts) | GLEIF LEI records, white-list file, TERYT and PRG states. Built as counts (#2740): `build_gleif` (LEIs by registration status as the measure; entity status, ELF legal form, entity category as one-at-a-time breakdowns; country of legal jurisdiction, voivodeship of the Polish legal address) and `build_mf_biala_lista` (entries by taxpayer status, masks; Poland only: the flat file has hashes, no region) put one daily observation per series into `fact_daily` at the snapshot date. Silver is latest-only, so the history lives in the build stage itself (#2797, `macros/snapshot_history.sql`): each build reads its own previous table and keeps its earlier dates for the kept series (GLEIF: the country and voivodeship totals by registration status; MF: every series); the breakdown series hold the newest date only. Dropping the table loses that history. The MF white list's reuse terms are unresolved, so its counts stay internal. OpenData.org has no Polish records (86.7 M US organisations, Nov 2026): not in Gold |
| Event / transaction | one event with its timestamp | votes, procurement awards, filings, vehicle positions |
| Relationship | entity × entity × relationship type × validity | GLEIF parent relationships, ownership, memberships |

Statistical observations stay long. Values are stored once, as published, with the
unit key; never summed across indicators, units or overlapping breakdowns. Facts of
different sources are drilled across through conformed dimensions, not unioned.

## Indicator catalogue

`dim_indicator` is the entry point for people and AI agents. One row per source
indicator with: definition, measure type and aggregation rule, unit, price base and
seasonal adjustment, frequencies, the dimensions available and their members, coverage
(geography, period range, observation count), licence, last source update and
freshness, primary CSA domain (+ secondary, SDG and COFOG tags), and `same_as` links to
equivalent indicators of other sources (with evidence; never merged). The portal search
and the semantic layer read from it; a short reviewed description per indicator
supports AI discovery.

**Domain** uses the UN Classification of Statistical Activities (CSA 2.1): data domains
1–5, areas (e.g. 101 Population, 205 Prices) and subareas (e.g. 20302 Energy). Each
indicator gets one primary area. Provider themes (Eurostat TOC, OECD categories, WDI
topics, BDL K/G/P, DBW areas) map through crosswalks.

## Geography

- **Schemes with vintages**: ISO 3166 / UN M49; NUTS 2016/2021/2024; LAU per year;
  TERYT (TERC units, SIMC localities); GUS KTS / BDL units; World Bank economies, regions
  and income groups (dated); Eurostat GEO codes. A member is (scheme, code, vintage) with
  valid_from/valid_to.
- **Flattened hierarchy** L0–L7 per scheme (for Poland: country, makroregion,
  województwo, region, podregion, powiat, gmina, …) so any level can be rolled up.
- **Cross-scheme bridge** (BDL ↔ TERC ↔ NUTS ↔ LAU, ISO ↔ WB ↔ Eurostat) with
  relationship type and an optional weight. BDL unit id → TERC = characters 3–4 + 8–12
  (to verify against the GUS KTS–TERYT table). Weights are analytical assumptions, never
  source facts; fine geography is never joined to coarser observations as if measured.
- **Aggregates** (EU27_2020, EA20, World Bank regions) are flagged members with a dated
  composition.
- **Boundaries**: PRG geometries are keyed by TERYT per edition (`spatial_feature`).

## Time

- `dim_calendar` (built; holds the former `dim_date`, D19): one row per day; date roles on facts (effective, publication, as-of).
- `dim_period`: SDMX TIME_PERIOD (YYYY, YYYY-Qn, YYYY-MM, YYYY-Www, YYYY-MM-DD …) with
  frequency, start and end day. Annual values are never expanded to days.
- `bridge_period_day` links each period to its days for filtering and alignment.

## Units and measures

Unit = base unit + multiplier + currency (UCUM for physical units, ISO 4217 for
currencies, SDMX CL_UNIT_MULT). Price base (current, constant, chain-linked + reference
year) and seasonal adjustment are separate dimensions even where Eurostat or WDI bake
them into a unit code or indicator name; Silver parses them with reviewed mapping tables.
Built (decision D33): `unit.csv` carries each unit's `base_unit_key` and `factor`, `unit_map.csv` maps the
sources' unit codes; facts keep the published value and unit, and only the KPI metrics convert, by pure scale, to
the KPI's target unit (docs/playbook.md "Units").

## Classifications

Versioned code lists with correspondence bridges: NACE Rev. 2/2.1 ↔ PKD 2007/2025 ↔
ISIC 4/5; CPA ↔ PKWiU; COICOP 2018; ISCED 2011 / ISCED-F 2013; ISCO-08 (KZiS);
HS/CN/SITC/BEC; ESA 2010 sectors; COFOG; ICD-10/11.

## Decisions taken (14–16 October 2026, under the owner's mandate)

1. **Latest version only across all layers (policy #822/#845, 16 October 2026):**
   Bronze, Silver and Gold hold only the latest version of every source entity. A Bronze
   load replaces the entity's previous version (superseded Landing files are pruned after each
   load); Silver models select the latest version per entity (or clear superseded batches);
   Gold fact and dimension tables are rebuilt from the deduplicated Silver tables. Superseded
   versions live only in the Landing Archive within configured retention.
2. **Local domain extensions beyond CSA:** only where CSA stops and a real source needs
   it (109.01 Media, 109.02 Sport); everything else maps to CSA codes.

Other open points are listed per dimension (`open_questions`) and marked `unverified`.

## Gold v1 (decided 27 Oct 2026)

1. Namespace gold; PoC tables keep their names without the poc_ prefix; v0 models dim_date, dim_period, dim_currency, dim_geography, dim_indicator, fact_observation, fact_fx_rate, fact_gold_price are deleted (dim_calendar replaces dim_date, PoC dim_geography replaces v0).
2. Keys stay natural strings (geography_key, measure_key, series_key as in the PoC); no hash keys in v1. Superseded by O58 (hash surrogate keys, natural keys kept as attributes; "Target model").
3. Geography: GUS KTS–TERYT correspondence for BDL ids, NUTS 3 ↔ podregion for DBW; name matching only as a reported fallback.
4. Measure rules per source stay as in the PoC for v1; per-domain refinements are new Tasks.
5. Facts: annual, half-yearly, quarterly, monthly, daily (`fact_quarterly` added for the zohelo-bi first slice: Eurostat, DBW and BDL quarterly series; `fact_semiannual` for half-yearly series, Eurostat minimum wages, #2743: a half-year is never folded into another frequency). Full coverage is per source and block, not per frequency (D35). To be replaced by facts per subject area and frequency (O54, "Target model").
6. Rows without a value are not loaded; status flags kept.
7. warehouse/entity/*.sql stay: they are per-entity models applied by warehouse/entity.py (design #875). The Silver models are not Gold (deviation from plan A-23, logged in docs/decisions.md); the per-block Gold models of decision D35 (`gold_*.sql`, added with #2831; docs/gold-coverage.md) are applied by `warehouse/observations.py` the same way.

Every loaded block of Eurostat, GUS BDL and GUS DBW in Gold by rule, on top of this model (O36): [gold-coverage.md](gold-coverage.md).
