# Gold, semantic layer and publishing: behaviour specification

Scope: `warehouse/models/gold*/`, the block writers, facts, KPI and semantic layer, and publishing to `06_published/`.

## GP-01 One common shape per observation `observed`
- Given a statistical source
- When it enters Gold
- Then it goes through one build stage with the common columns and shared dimensions

Evidence: `docs/playbook.md` step 7, `docs/model.md`. Enforced by: `repo_check` (`gold_blocks`), dbt tests.

## GP-02 One value per series and period `observed`
- Given the facts
- When they are built
- Then no series has two values for one date, and a duplicate fails the build

Evidence: `warehouse/tests/fact_grain*.sql`, `warehouse/facts.py`. Enforced by: tests and writer.

## GP-03 Values as published, never mixed `observed`
- Given values of different sources or units
- When they are stored or published
- Then each is kept as published; only pure scale is converted, never currencies or bases

Evidence: `docs/model.md` "Fact kinds", `docs/published.md` "Units" (D33). Enforced by: `warehouse/kpi.py`, warning test.

## GP-04 No licence, no publication `observed`
- Given a source whose licence is unresolved or missing
- When files are published
- Then none of its numbers is in them

Evidence: `docs/published.md` "Licence gate" (O37), `publish.py` `licence_gated()`. Enforced by: code.
106 of 306 KPIs have no mapped source with a settled licence (`gaps.md` K6).
Owner, 22 Dec 2026 (`confirmed`): a licence is settled when a website needs the indicator.

## GP-05 Published files are checked `observed`
- Given a published file
- When it is written
- Then JSON files are checked against their schema, and latest values are read back against Gold

Evidence: `publish.py` `schema_checked()`, `docs/published.md` "Who checks what". Enforced by: code. Parquet, calendar
and map files have no such schema check on writing (`inferred` from the calls found).

## GP-06 Draft indicators are marked `observed`
- Given a KPI
- When it is published
- Then the newer contract (v2) includes it whatever its status, marked `draft` or `published`; v1 includes only `published`

Evidence: `docs/published.md` (O37), `publish.py`. 299 of 306 KPIs are `draft`. What a KPI needs to become
`published` is not written down (`inferred`).
Owner, 22 Dec 2026 (`confirmed`): a script works it out from K1 to K6 (#3733).

## GP-07 Per-block Gold by rule `observed`
- Given a loaded Silver block of a source that authorizes gold.observations
- When the activity runs
- Then the block gets observations, series, measures, geography, breakdown, slot and member rows in gold.<source>_* with one file per block
- And a block is rewritten only when its Silver files, Gold SQL, geography mapping or sex/age maps changed
- And files are never overwritten in place

Evidence: warehouse/observations.py, docs/gold-coverage.md

## GP-08 Rejected and removed blocks `observed`
- Given a block that fails its grain or breakdown checks, or a partial Silver listing
- When the block writer runs
- Then the block is recorded in gold.observations_rejected and keeps its earlier rows
- And more than eight breakdown slots rejects the block
- And a run that would remove more than 5% of held blocks (at least 10) removes nothing and fails

Evidence: warehouse/observations.py, warehouse/tests/fact_grain.sql

## GP-09 Per-block load order and budget `observed`
- Given more blocks than one run can take
- When gold.observations runs
- Then Polish regions load first, then countries, then the rest; large blocks run alone; a block that does not fit the time left waits
- And a first load is started by hand with a filter; failures or a refused removal exit 2

Evidence: warehouse/observations.py (O43)

## GP-10 Curated feed to subject facts `observed`
- Given registered build stages gold_stage.build_*
- When gold.facts runs
- Then each block is written to gold.fact_<subject>_<frequency> with keys not null, series_key x date_key unique and no hand key ending @freq
- And a rejected block keeps its earlier files and the job fails at the end so publish does not run
- And unassigned rows go to no fact; unplaced frequency X is counted

Evidence: warehouse/facts.py

## GP-11 Trial writes are isolated `observed`
- Given gold.facts or gold.observations with --trial
- When it writes
- Then tables go to a zz_dev_ namespace

Evidence: warehouse/facts.py, warehouse/observations.py

## GP-12 External Gold materialization `observed`
- Given a Gold model materialized gold_external
- When dbt runs
- Then dbt does not write the table; the writer in facts.py/observations.py owns it

Evidence: warehouse/macros/materializations/gold_external.sql

## GP-13 Per-source Gold registration `observed`
- Given warehouse/macros/sources/<source>.sql
- When a shared Gold model builds
- Then it finds each source's block, activated blocks and geography codes by name; adding a source changes no shared file

Evidence: warehouse/macros/source_registration.sql, docs/source-registration.md (D34)

## GP-14 Conformed dimensions and surrogate keys `observed`
- Given dimension values in Gold
- When facts and dimensions are built
- Then each surrogate key is the first 64 bits of md5 of '<dim>|<parts>', NULL parts make a NULL key that fails not_null
- And sex and age are mapped only by exact code; no slot is _Z, total _T, unmapped _X

Evidence: warehouse/macros/poc_keys.sql, ops/gold_keys.py, docs/model.md

## GP-15 Gold shape is closed `observed`
- Given a pull request adding a Gold model, seed or `gold:` entry
- When repo_check runs
- Then it fails unless the table is a subject fact, conformed dim, source dim, bridge or fixed per-block family table
- And the grandfathered lists only shrink

Evidence: ops/repo_check.py gold_shape, ops/gold_shape.yaml

## GP-16 Catalogue tables `observed`
- Given gold.coverage and the activated measures
- When the catalogue models build
- Then dim_dataset holds one row per source block; dim_measure one row per activated measure plus one per block not activated, with dataset_key
- And a block without a readable name is named '<source> · <code>'
- And kpi_dimension lists the dimensions per KPI and measure; dim_dimension the axes

Evidence: warehouse/models/gold/dim_dataset.sql, poc_dim_measure.sql, kpi_dimension.sql, dim_dimension.sql

## GP-17 Semantic layer is generated `observed`
- Given the subject facts and seeds
- When warehouse/semantic.py runs
- Then it writes the fact models, semantic models and one metric per KPI; aggregation is sum, stock or average from indicator_additivity
- And `--check` fails when the files differ from a fresh generation

Evidence: warehouse/semantic.py

## GP-18 KPI rows from facts `observed`
- Given a KPI with a metric definition
- When gold.publish reads it
- Then rows come from subject facts and dimensions through bridge_kpi_measure; total series only, _X excluded
- And values are rescaled only by pure power-of-ten ratios (D33)
- And unassigned, absent or unmodelled facts are reported; snapshot inconsistency or orphan keys stop the read

Evidence: warehouse/kpi.py, warehouse/macros/poc_metrics.sql

## GP-19 Publish reads everything before writing `observed`
- Given the Gold tables publish needs
- When gold.publish starts
- Then all are read before the first write
- And if live tables are missing it waits up to 9 minutes and defers; it fails when live files are older than 6 hours
- And a KPI without a live file is not waited for

Evidence: warehouse/publish.py preload(), deferred()

## GP-20 v1 KPI files `observed`
- Given KPIs with status published and a licensed source
- When gold.publish runs
- Then it writes kpi/<key>/latest.json and series.parquet, at most 100 kB and 20 MB, else the run fails
- And fx_rate has no latest.json
- And files of KPIs no longer publishable are removed last

Evidence: warehouse/publish.py, docs/published.md

## GP-21 v1 catalog, geo, feed and status `observed`
- Given a successful publish
- When files are written
- Then catalog/*.parquet and catalog.json, manifest.json, status.json with a late flag, feed/calendar.ics, geo geojson with expected counts country 1, voivodeship 16, powiat 380, gmina 2479, and review/tables.json
- And freshness is listed as not built

Evidence: warehouse/publish.py

## GP-22 Schema and value read-back `observed`
- Given published JSON files
- When they are written
- Then each is checked against its schema in warehouse/published/schemas
- And latest.json values are read back against Gold and a difference fails the run

Evidence: warehouse/publish.py schema_checked(), compare_latest()

## GP-23 Topics layer `observed`
- Given news headlines, GDELT volume, Wikipedia views and topic seeds
- When the build and publish run
- Then topic_matches, topic_daily, topic_rank and topic_quality are built from settings in warehouse.yaml; a fail row in topic_quality fails the build
- And topics.json is written only as a review copy while topics.publish is false

Evidence: warehouse/models/gold/topics/, warehouse/macros/topics.sql, docs/topics.md

## GP-24 v2 KPI set `observed`
- Given published_v2 true
- When gold.publish writes 06_published/v2/
- Then a KPI is included when a ready, licensed v2 map row exists, whatever its draft status
- And daily series are shown as monthly means and latest skips the current month; a duplicate period fails
- And when a KPI in scope is not built while live, nothing is written
- And numbers are read back against Gold; gzip limits catalog 1 MB, latest 300 kB, series 1 MB, briefs 100 kB

Evidence: warehouse/publish_v2.py, docs/published.md v2

## GP-25 Release briefs `observed`
- Given a newer period in latest.json than in the previous publish
- When v2 is written
- Then a brief is added and kept for window_days, with highest/lowest-since flags over at least extreme_min_periods values

Evidence: warehouse/publish_v2.py, warehouse/warehouse.yaml briefs

## GP-26 Internal table catalog `observed`
- Given a prod build on the Pipeline workflow on main
- When it succeeds or has nothing to build
- Then _portal_catalog/v1/catalog.json is written (to be retired, #1130)
- And other branches and workflows write nothing

Evidence: warehouse/catalog.py, warehouse/build.py

## GP-27 Semantic manifest `observed`
- Given a published KPI with a metric
- When publish writes manifest.json
- Then it lists table, unit and dimensions from dbt artifacts; a missing fact raises

Evidence: warehouse/catalog.py manifest_object()

## GP-28 Measure names by batch `observed`
- Given activated or waiting measures without bilingual names
- When the batch-labels workflow runs
- Then names go to warehouse/seed_rows/measure_name/ only when every check passes for them; the workflow writes nothing to R2

Evidence: ops/measure_names.py (O47)

## GP-29 Every measure dataset is in the catalogue `inferred`
- Given gold.dim_measure and gold.dim_dataset
- When the catalogue is built
- Then every dim_measure.dataset_key has a dim_dataset row; until keys are aligned the check warns

Evidence: warehouse/models/gold/_gold.yml, issue #2217

## GP-30 One internal catalog file `inferred`
- Given the portal worker reads 06_published/v1/review/tables.json
- When a Gold build succeeds
- Then silver_gold.build writes no _portal_catalog/ object and no reader falls back to it

Evidence: warehouse/catalog.py, portal/worker/src/index.js, issues #1084 and #1130

## GP-31 No legacy breakdown columns `inferred`
- Given a per-block series table written before P3 whose blocks have all been rewritten
- When gold.observations runs
- Then the table has no breakdown_json or breakdown_label_json column

Evidence: warehouse/observations.py LEGACY_COLUMNS, issue #3649

## GP-32 Draft status is worked out from K1 to K6 `inferred`
- Given the KPI list in warehouse/seed_rows/kpi/
- When the status script runs
- Then a KPI meeting K1 to K6 is published and any other is draft
- And repo checks fail when a status differs from the script, once the owner has reviewed the list

Evidence: .spec-engine/brownfield/mandatory-elements.md, issue #3733

## GP-33 gold.bridge_kpi_measure `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.bridge_kpi_measure` holds: KPI × activated measure with the units of the KPI layer (Gold redesign P1, #3609; D33): the target unit, the source unit from unit_map.csv and the pure-scale ratio between them. Facts keep values as published; a KPI value is value × ratio where ratio is set. One row per KPI and measure (best-priority pattern).
- And these declared checks hold: unique, not_null(kpi_key), relationships(kpi_key), not_null(measure_key), relationships(measure_key), not_null(indicator_sk), relationships(indicator_sk), not_null(source_system)
- And test `dim_indicator_sum_kpi_additivity` passes: Gold redesign P2 (#3633 item 8): a KPI aggregated by sum has no non_additive measure. A sum KPI is one with a kpi_v2_map row of aggregation sum, or one of warehouse/semantic.py SUMS (population, gdp_current_prices, the Gold v1 sums without a kpi_v2_map row); its measures are its …
- And test `kpi_geography_unmatched` passes: KPI values of the curated feed (the Gold build stages of a frequency with a fact word, below: the rows warehouse/facts.py writes as the `curated:` blocks of the subject facts; P4 PR 7, #3665): the total-series observations of a published KPI's measures (gold.bridge_kpi_measure) that gold.publish …
- And test `kpi_keys_match_bridge` passes: Gold redesign P1 (#3609): dim_measure.kpi_keys and gold.bridge_kpi_measure must name the same KPI × measure pairs. The semantic layer filters KPIs by kpi_keys and the export joins the bridge; a difference means a KPI metric and the published file would read different measures.
- And test `kpi_measure_activated` passes: gold.publish joins the facts to poc_dim_measure and gold.bridge_kpi_measure on measure_key (warehouse/kpi.py), and gold.coverage enters poc_dim_measure as activated = false rows. The export is right only while no coverage row can reach a KPI row.
- And test `kpi_unit_base` passes: KPI units (decision D33, gold.bridge_kpi_measure): a KPI measure whose source unit (unit_map.csv row of its unit code) and target unit (kpi_measure.csv unit_key, else the KPI's unit) have different base units in unit.csv.
- And test `kpi_unit_unmapped` passes: KPI units (decision D33, gold.bridge_kpi_measure): KPI measures whose source unit code has no unit_map.csv row (or whose target unit is not in unit.csv). Their values stay as published, without conversion, and the KPI `unit` is the published unit code.
- And test `kpi_value_range` passes: KPI values (Gold redesign P1, #3609): every value of a KPI defined in the semantic layer (a metric under semantic_models/kpi/, found through its meta kpi_key) lies within the plausible range for its KPI, source and measure.
- And test `unit_map_pattern_ties` passes: unit_map.csv (decision D33): a KPI measure whose unit code is matched by two or more unit_map rows with patterns of the same, longest length. gold.bridge_kpi_measure takes the longest matching measure_key_pattern; a tie would make the source unit depend on row order.

Evidence: warehouse/models/gold/bridge_kpi_measure.sql, warehouse/models/gold/_gold.yml

## GP-34 gold.cez_medicinal_product `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.cez_medicinal_product` holds: Gold entity table (register source): one row per medicinal product (human or veterinary) of the Centrum e-Zdrowia register of medicinal products (register PLS-042) at the newest daily export, keyed by the register's own product_id, every Silver attribute as published (names, form, strength, authorisation holder, procedure, authorisation number and validity, legal basis, animal-use ban, ATC codes). National register: no territory key. Licence as gold.cez_pharmacy.
- And these declared checks hold: not_null(product_id), unique(product_id), not_null(state_date), not_null(product_type), not_null(procedure_type), not_null(atc_codes), not_null(raw_sha256)

Evidence: warehouse/models/gold/cez_medicinal_product.sql, warehouse/models/gold/_cez_registers.yml, ingestion/sources/cez_registers.yaml

## GP-35 gold.cez_pharmacy `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.cez_pharmacy` holds: Gold entity table (register source): one row per pharmacy permit record of the Centrum e-Zdrowia register of pharmacies (register PLS-041) at the newest daily export, keyed by the register's own pharmacy_id, every status, every Silver attribute as published (type, status, permit kind and dates, issuing authority, printed voivodeship, powiat and gmina names, locality, TERC and SIMC, mail order). No name, street, contact, owner or manager (never loaded). voivodeship_key and powiat_key through poc_map_geography source cez_registers by the build stage's rule; '_X' when the map does not hold the code (source code kept). Licence cc_by_4_0_cez_registers (open-conditional); attribution "Źródło: Centrum e-Zdrowia, dane.gov.pl" with the dataset title and date.
- And these declared checks hold: not_null(pharmacy_id), unique(pharmacy_id), not_null(state_date), not_null(status), not_null(pharmacy_type), not_null(voivodeship_key), not_null(powiat_source_code), not_null(powiat_key), not_null(raw_sha256)

Evidence: warehouse/models/gold/cez_pharmacy.sql, warehouse/models/gold/_cez_registers.yml, ingestion/sources/cez_registers.yaml

## GP-36 gold.cez_wholesaler `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.cez_wholesaler` holds: Gold entity table (register source): one row per wholesaler permit record of the Centrum e-Zdrowia register of pharmaceutical wholesalers (register PLS-043) at the newest daily export, keyed by the register's own wholesaler_id, every status, every Silver attribute as published (type, status, permit dates, printed voivodeship, powiat and gmina names, locality, TERC and SIMC). No name, street, owner or case signature (never loaded). voivodeship_key and powiat_key through poc_map_geography source cez_registers; powiat_key '_Z' for an empty powiat name, '_X' when the map does not hold the code. Licence as gold.cez_pharmacy.
- And these declared checks hold: not_null(wholesaler_id), unique(wholesaler_id), not_null(state_date), not_null(status), not_null(wholesaler_type), not_null(voivodeship_key), not_null(powiat_key), not_null(raw_sha256)

Evidence: warehouse/models/gold/cez_wholesaler.sql, warehouse/models/gold/_cez_registers.yml, ingestion/sources/cez_registers.yaml

## GP-37 gold.company_uk_poland_origin `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.company_uk_poland_origin` holds: One row per company on the UK register whose country of origin is Poland (newest Companies House snapshot): overseas companies with a UK establishment and overseas entities owning UK property. Keyed by the Companies House number; no Polish identifier in the source.
- And these declared checks hold: not_null(company_key), unique(company_key), not_null(company_number), unique(company_number), not_null(company_name), accepted_values(country_of_origin), accepted_values(company_status), accepted_values(company_category), not_null(snapshot_date), not_null(raw_sha256)
- And test `companies_house_poland_origin_complete` passes: Companies House (#1502): silver.companies_house_poland_origin is complete. Bronze holds the newest snapshot only and the loader writes Silver from that file, so the Silver rows equal the Bronze rows whose country of origin is POLAND, all from the Bronze file (raw_sha256), one row per company …

Evidence: warehouse/models/gold/company_uk_poland_origin.sql, warehouse/models/gold/_companies_house.yml, ingestion/sources/companies_house.yaml

## GP-38 gold.dim_dataset `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.dim_dataset` holds: Catalogue datasets, one row per source block (key source:block), from gold.coverage.
- And these declared checks hold: not_null(dataset_key), unique(dataset_key), not_null(source_key), not_null(name), not_null(status)

Evidence: warehouse/models/gold/dim_dataset.sql, warehouse/models/gold/dim_dataset.yml

## GP-39 gold.dim_dimension `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.dim_dimension` holds: Catalogue axes, one row per dimension a measure can be cut by; conformed axes named by the dimension seed.
- And these declared checks hold: not_null(dimension_key), unique(dimension_key), not_null(name_en), not_null(name_pl), not_null(kind), accepted_values(kind)

Evidence: warehouse/models/gold/dim_dimension.sql, warehouse/models/gold/dim_dimension.yml

## GP-40 gold.esef_filing `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.esef_filing` holds: One row per ESEF annual financial report filing of a Polish issuer held by filings.xbrl.org (XBRL International), keyed by the repository's filing id; issuer LEI, period end, date added, validation counts (errors, warnings, inconsistencies of the repository's own validation). Language versions and refilings are separate rows, and so are a separate and a consolidated report of one issuer and period. The repository says it is not complete (Polish filings last added 2024-07-30). Licence unresolved: internal.
- And these declared checks hold: not_null(fxo_id), unique(fxo_id), not_null(lei), not_null(period_end), not_null(period_end_year), not_null(filing_sequence)

Evidence: warehouse/models/gold/esef_filing.sql, warehouse/models/gold/_xbrl_filings.yml, ingestion/sources/xbrl_filings.yaml

## GP-41 gold.esef_financial_fact `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.esef_financial_fact` holds: Entity-level revenue (ifrs-full:Revenue) and profit or loss (ifrs-full:ProfitLoss) of the reporting period as tagged in the ESEF annual reports of Polish issuers held by filings.xbrl.org. Grain: fxo_id × concept × unit_code (filing level: nothing is picked between language versions or refilings; a filing with several candidate facts for a concept is left out). Values in the currency published, not converted, not aggregated. Licence unresolved: internal.
- And these declared checks hold: unique, not_null(fxo_id), not_null(lei), not_null(filings_for_period), not_null(concept), not_null(measure), accepted_values(measure), not_null(period_start), not_null(period_end), not_null(period_end_year), not_null(unit_code), not_null(value)
- And test `esef_issuer_period_values_differ` passes: gold.esef_financial_fact: several filings of one issuer and period end (language versions, refilings) state different values for one concept, reporting period and unit. The table keeps every filing (grain fxo_id), so nothing is hidden or picked; a reader who needs one value per issuer and period …

Evidence: warehouse/models/gold/esef_financial_fact.sql, warehouse/models/gold/_xbrl_filings.yml, ingestion/sources/xbrl_filings.yaml

## GP-42 gold.esef_issuer `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.esef_issuer` holds: One row per issuer (LEI) with at least one ESEF annual financial report held by filings.xbrl.org for Poland: name as the repository gives it, number of filings and period ends, first and last period end. Licence unresolved: internal.
- And these declared checks hold: not_null(lei), unique(lei), not_null(issuer_name), not_null(filings)

Evidence: warehouse/models/gold/esef_issuer.sql, warehouse/models/gold/_xbrl_filings.yml, ingestion/sources/xbrl_filings.yaml

## GP-43 gold.fact_education_annual `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_education_annual` holds: Education and science, annual: the subject fact (periodic snapshot) of education, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_education_annual.sql, warehouse/models/gold/facts/_facts.yml

## GP-44 gold.fact_education_daily `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_education_daily` holds: Education and science, daily: the subject fact (periodic snapshot) of education, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_education_daily.sql, warehouse/models/gold/facts/_facts.yml

## GP-45 gold.fact_energy_environment_annual `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_energy_environment_annual` holds: Energy and environment, annual: the subject fact (periodic snapshot) of energy_environment, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_energy_environment_annual.sql, warehouse/models/gold/facts/_facts.yml

## GP-46 gold.fact_energy_environment_daily `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_energy_environment_daily` holds: Energy and environment, daily: the subject fact (periodic snapshot) of energy_environment, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_energy_environment_daily.sql, warehouse/models/gold/facts/_facts.yml

## GP-47 gold.fact_energy_environment_monthly `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_energy_environment_monthly` holds: Energy and environment, monthly: the subject fact (periodic snapshot) of energy_environment, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_energy_environment_monthly.sql, warehouse/models/gold/facts/_facts.yml

## GP-48 gold.fact_energy_environment_quarterly `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_energy_environment_quarterly` holds: Energy and environment, quarterly: the subject fact (periodic snapshot) of energy_environment, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_energy_environment_quarterly.sql, warehouse/models/gold/facts/_facts.yml

## GP-49 gold.fact_enterprises_annual `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_enterprises_annual` holds: Enterprises and business cycle, annual: the subject fact (periodic snapshot) of enterprises, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_enterprises_annual.sql, warehouse/models/gold/facts/_facts.yml

## GP-50 gold.fact_enterprises_daily `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_enterprises_daily` holds: Enterprises and business cycle, daily: the subject fact (periodic snapshot) of enterprises, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_enterprises_daily.sql, warehouse/models/gold/facts/_facts.yml

## GP-51 gold.fact_enterprises_monthly `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_enterprises_monthly` holds: Enterprises and business cycle, monthly: the subject fact (periodic snapshot) of enterprises, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_enterprises_monthly.sql, warehouse/models/gold/facts/_facts.yml

## GP-52 gold.fact_enterprises_quarterly `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_enterprises_quarterly` holds: Enterprises and business cycle, quarterly: the subject fact (periodic snapshot) of enterprises, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_enterprises_quarterly.sql, warehouse/models/gold/facts/_facts.yml

## GP-53 gold.fact_external_financial_annual `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_external_financial_annual` holds: External sector, money and financial markets, annual: the subject fact (periodic snapshot) of external_financial, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_external_financial_annual.sql, warehouse/models/gold/facts/_facts.yml

## GP-54 gold.fact_external_financial_daily `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_external_financial_daily` holds: External sector, money and financial markets, daily: the subject fact (periodic snapshot) of external_financial, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_external_financial_daily.sql, warehouse/models/gold/facts/_facts.yml

## GP-55 gold.fact_external_financial_monthly `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_external_financial_monthly` holds: External sector, money and financial markets, monthly: the subject fact (periodic snapshot) of external_financial, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_external_financial_monthly.sql, warehouse/models/gold/facts/_facts.yml

## GP-56 gold.fact_external_financial_quarterly `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_external_financial_quarterly` holds: External sector, money and financial markets, quarterly: the subject fact (periodic snapshot) of external_financial, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_external_financial_quarterly.sql, warehouse/models/gold/facts/_facts.yml

## GP-57 gold.fact_governance_annual `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_governance_annual` holds: State, law and safety (counts), annual: the subject fact (periodic snapshot) of governance, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_governance_annual.sql, warehouse/models/gold/facts/_facts.yml

## GP-58 gold.fact_governance_daily `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_governance_daily` holds: State, law and safety (counts), daily: the subject fact (periodic snapshot) of governance, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_governance_daily.sql, warehouse/models/gold/facts/_facts.yml

## GP-59 gold.fact_governance_monthly `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_governance_monthly` holds: State, law and safety (counts), monthly: the subject fact (periodic snapshot) of governance, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_governance_monthly.sql, warehouse/models/gold/facts/_facts.yml

## GP-60 gold.fact_health_annual `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_health_annual` holds: Health, annual: the subject fact (periodic snapshot) of health, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_health_annual.sql, warehouse/models/gold/facts/_facts.yml

## GP-61 gold.fact_health_daily `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_health_daily` holds: Health, daily: the subject fact (periodic snapshot) of health, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_health_daily.sql, warehouse/models/gold/facts/_facts.yml

## GP-62 gold.fact_health_monthly `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_health_monthly` holds: Health, monthly: the subject fact (periodic snapshot) of health, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_health_monthly.sql, warehouse/models/gold/facts/_facts.yml

## GP-63 gold.fact_health_weekly `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_health_weekly` holds: Health, weekly: the subject fact (periodic snapshot) of health, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_health_weekly.sql, warehouse/models/gold/facts/_facts.yml

## GP-64 gold.fact_housing_territory_annual `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_housing_territory_annual` holds: Housing and territory, annual: the subject fact (periodic snapshot) of housing_territory, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_housing_territory_annual.sql, warehouse/models/gold/facts/_facts.yml

## GP-65 gold.fact_housing_territory_daily `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_housing_territory_daily` holds: Housing and territory, daily: the subject fact (periodic snapshot) of housing_territory, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_housing_territory_daily.sql, warehouse/models/gold/facts/_facts.yml

## GP-66 gold.fact_housing_territory_monthly `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_housing_territory_monthly` holds: Housing and territory, monthly: the subject fact (periodic snapshot) of housing_territory, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_housing_territory_monthly.sql, warehouse/models/gold/facts/_facts.yml

## GP-67 gold.fact_housing_territory_quarterly `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_housing_territory_quarterly` holds: Housing and territory, quarterly: the subject fact (periodic snapshot) of housing_territory, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_housing_territory_quarterly.sql, warehouse/models/gold/facts/_facts.yml

## GP-68 gold.fact_labour_market_annual `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_labour_market_annual` holds: Labour market, annual: the subject fact (periodic snapshot) of labour_market, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_labour_market_annual.sql, warehouse/models/gold/facts/_facts.yml

## GP-69 gold.fact_labour_market_monthly `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_labour_market_monthly` holds: Labour market, monthly: the subject fact (periodic snapshot) of labour_market, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_labour_market_monthly.sql, warehouse/models/gold/facts/_facts.yml

## GP-70 gold.fact_labour_market_quarterly `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_labour_market_quarterly` holds: Labour market, quarterly: the subject fact (periodic snapshot) of labour_market, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_labour_market_quarterly.sql, warehouse/models/gold/facts/_facts.yml

## GP-71 gold.fact_labour_market_semiannual `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_labour_market_semiannual` holds: Labour market, semiannual: the subject fact (periodic snapshot) of labour_market, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_labour_market_semiannual.sql, warehouse/models/gold/facts/_facts.yml

## GP-72 gold.fact_living_conditions_annual `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_living_conditions_annual` holds: Income and living conditions, annual: the subject fact (periodic snapshot) of living_conditions, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_living_conditions_annual.sql, warehouse/models/gold/facts/_facts.yml

## GP-73 gold.fact_living_conditions_monthly `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_living_conditions_monthly` holds: Income and living conditions, monthly: the subject fact (periodic snapshot) of living_conditions, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_living_conditions_monthly.sql, warehouse/models/gold/facts/_facts.yml

## GP-74 gold.fact_living_conditions_quarterly `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_living_conditions_quarterly` holds: Income and living conditions, quarterly: the subject fact (periodic snapshot) of living_conditions, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_living_conditions_quarterly.sql, warehouse/models/gold/facts/_facts.yml

## GP-75 gold.fact_national_accounts_annual `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_national_accounts_annual` holds: National accounts, annual: the subject fact (periodic snapshot) of national_accounts, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_national_accounts_annual.sql, warehouse/models/gold/facts/_facts.yml

## GP-76 gold.fact_national_accounts_quarterly `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_national_accounts_quarterly` holds: National accounts, quarterly: the subject fact (periodic snapshot) of national_accounts, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_national_accounts_quarterly.sql, warehouse/models/gold/facts/_facts.yml

## GP-77 gold.fact_population_annual `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_population_annual` holds: Population, annual: the subject fact (periodic snapshot) of population, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_population_annual.sql, warehouse/models/gold/facts/_facts.yml

## GP-78 gold.fact_population_monthly `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_population_monthly` holds: Population, monthly: the subject fact (periodic snapshot) of population, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_population_monthly.sql, warehouse/models/gold/facts/_facts.yml

## GP-79 gold.fact_population_quarterly `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_population_quarterly` holds: Population, quarterly: the subject fact (periodic snapshot) of population, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_population_quarterly.sql, warehouse/models/gold/facts/_facts.yml

## GP-80 gold.fact_population_weekly `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_population_weekly` holds: Population, weekly: the subject fact (periodic snapshot) of population, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_population_weekly.sql, warehouse/models/gold/facts/_facts.yml

## GP-81 gold.fact_prices_annual `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_prices_annual` holds: Prices, annual: the subject fact (periodic snapshot) of prices, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_prices_annual.sql, warehouse/models/gold/facts/_facts.yml

## GP-82 gold.fact_prices_monthly `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_prices_monthly` holds: Prices, monthly: the subject fact (periodic snapshot) of prices, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_prices_monthly.sql, warehouse/models/gold/facts/_facts.yml

## GP-83 gold.fact_prices_quarterly `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_prices_quarterly` holds: Prices, quarterly: the subject fact (periodic snapshot) of prices, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_prices_quarterly.sql, warehouse/models/gold/facts/_facts.yml

## GP-84 gold.fact_prices_semiannual `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_prices_semiannual` holds: Prices, semiannual: the subject fact (periodic snapshot) of prices, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_prices_semiannual.sql, warehouse/models/gold/facts/_facts.yml

## GP-85 gold.fact_public_finance_annual `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_public_finance_annual` holds: Public finance, annual: the subject fact (periodic snapshot) of public_finance, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_public_finance_annual.sql, warehouse/models/gold/facts/_facts.yml

## GP-86 gold.fact_public_finance_monthly `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_public_finance_monthly` holds: Public finance, monthly: the subject fact (periodic snapshot) of public_finance, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_public_finance_monthly.sql, warehouse/models/gold/facts/_facts.yml

## GP-87 gold.fact_public_finance_quarterly `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_public_finance_quarterly` holds: Public finance, quarterly: the subject fact (periodic snapshot) of public_finance, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_public_finance_quarterly.sql, warehouse/models/gold/facts/_facts.yml

## GP-88 gold.fact_society_annual `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_society_annual` holds: Society and culture, annual: the subject fact (periodic snapshot) of society, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_society_annual.sql, warehouse/models/gold/facts/_facts.yml

## GP-89 gold.fact_society_daily `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_society_daily` holds: Society and culture, daily: the subject fact (periodic snapshot) of society, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_society_daily.sql, warehouse/models/gold/facts/_facts.yml

## GP-90 gold.fact_transport_digital_annual `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_transport_digital_annual` holds: Transport and digital, annual: the subject fact (periodic snapshot) of transport_digital, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_transport_digital_annual.sql, warehouse/models/gold/facts/_facts.yml

## GP-91 gold.fact_transport_digital_daily `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_transport_digital_daily` holds: Transport and digital, daily: the subject fact (periodic snapshot) of transport_digital, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_transport_digital_daily.sql, warehouse/models/gold/facts/_facts.yml

## GP-92 gold.fact_transport_digital_monthly `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_transport_digital_monthly` holds: Transport and digital, monthly: the subject fact (periodic snapshot) of transport_digital, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_transport_digital_monthly.sql, warehouse/models/gold/facts/_facts.yml

## GP-93 gold.fact_transport_digital_quarterly `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.fact_transport_digital_quarterly` holds: Transport and digital, quarterly: the subject fact (periodic snapshot) of transport_digital, one row per series and period (series_key, date_key), values and units as published (D33). Per-block files written only by warehouse/observations.py (gold_block rule:<source>:<block>) and warehouse/facts.py (curated:<build stage model>); dbt checks the table and never writes it (gold_external). Sources are drilled across, never summed together: a sum or average is meaningful only for ONE source, ONE unit and ONE geography level, and only where dim_indicator.additivity allows it.
- And these declared checks hold: gold_grain, not_null(date_key), not_null(series_key), not_null(measure_key), not_null(indicator_sk), not_null(gold_block), accepted_values(frequency)

Evidence: warehouse/models/gold/facts/fact_transport_digital_quarterly.sql, warehouse/models/gold/facts/_facts.yml

## GP-94 gold.filing_gpw_ebi `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.filing_gpw_ebi` holds: One row per EBI report in GPW's report list (register CD-007, from 1 January 2025, accumulating): geru_id, publication time (Warsaw), category, report number, issuer name and ISIN (where listed), link. The list gives no KRS, NIP, REGON or LEI; titles are not stored. Terms unresolved: internal only.
- And these declared checks hold: not_null(report_id), unique(report_id), not_null(issuer_name), not_null(published_at)

Evidence: warehouse/models/gold/filing_gpw_ebi.sql, warehouse/models/gold/_gpw_ebi.yml, ingestion/sources/gpw_ebi.yaml

## GP-95 gold.filing_knf_espi `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.filing_knf_espi` holds: One row per ESPI report in KNF's OAM list (register CD-006, from 1 January 2025, accumulating): OAM document id, issuer name, day received, ESPI form code, link. The list gives no issuer identifier (KRS, NIP, REGON, LEI, ISIN), so no join to GLEIF; titles are not stored. Terms unresolved: internal only.
- And these declared checks hold: not_null(report_id), unique(report_id), not_null(issuer_name), not_null(received_date)

Evidence: warehouse/models/gold/filing_knf_espi.sql, warehouse/models/gold/_knf_espi.yml, ingestion/sources/knf_espi.yaml

## GP-96 gold.gddkia_mop_rest_area `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.gddkia_mop_rest_area` holds: Entity table: one row per rest area (MOP) or parking of the newest edition of GDDKiA's MOP table, keyed by the producer's row number Lp.; edition month as date_key, the printed voivodeship as geography_key, branch, locality, name, current and target category and manager as published (silver.gddkia_mop_rest_areas). Licence unresolved: internal.
- And these declared checks hold: not_null(lp), unique(lp), not_null(date_key), not_null(geography_key)

Evidence: warehouse/models/gold/gddkia_mop_rest_area.sql, warehouse/models/gold/_gddkia_mop.yml, ingestion/sources/gddkia_mop.yaml

## GP-97 gold.geo_neighbour `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.geo_neighbour` holds: Contiguity of Polish voivodeships, powiats and gminas from the full-resolution PRG boundaries: one row per unit × neighbour of the same level, both directions; shared border in km (EPSG:2180); rook = shared line, queen = point contact only (a textbook queen matrix takes every row). tests/geo_neighbour_symmetry.sql.
- And these declared checks hold: unique, not_null(geography_key), relationships(geography_key), not_null(neighbour_key), relationships(neighbour_key), accepted_values(contiguity)
- And test `geo_neighbour_symmetry` passes: gold.geo_neighbour (#2739): every pair (a, b) has its mirror (b, a) with the same level, shared border and contiguity, so the weight matrices built from it are symmetric. Returns the pairs without a mirror.

Evidence: warehouse/models/gold/geo_neighbour.sql, warehouse/models/gold/_gold.yml, ingestion/sources/gugik_prg.yaml

## GP-98 gold.geo_unit `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.geo_unit` holds: One row per Polish administrative unit with a PRG boundary (country, voivodeships, powiats, gminas): PRG area, centroid (lon/lat, computed in EPSG:2180), number of neighbours, PRG validity and edition. The country row's area includes internal and territorial sea waters (area_includes_sea).
- And these declared checks hold: not_null(geography_key), unique(geography_key), relationships(geography_key)

Evidence: warehouse/models/gold/geo_unit.sql, warehouse/models/gold/_gold.yml, ingestion/sources/gugik_prg.yaml

## GP-99 gold.geo_unit_wikidata `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.geo_unit_wikidata` holds: One row per Polish voivodeship, powiat and gmina (current TERYT code) that Wikidata holds: QID, labels pl/en, population with point in time, area (km2 or ha as published), coordinates, official website, Wikipedia articles pl/en (Wikidata, CC0; selection rule in silver.wikidata_terc_attributes).
- And these declared checks hold: not_null(geography_key), unique(geography_key), not_null(wikidata_qid)

Evidence: warehouse/models/gold/geo_unit_wikidata.sql, warehouse/models/gold/_wikidata.yml, ingestion/sources/wikidata.yaml

## GP-100 gold.government_drafts `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.government_drafts` holds: Entity table (documents): one row per government draft on the work list of the Council of Ministers (register PLG-034, #491), keyed by the work-list number; date_key = the day it was published on the list. Kind, type, bodies, status and the planned adoption (free text, a plan) as published; no texts of the drafts and no personal data.
- And these declared checks hold: not_null(draft_number), unique(draft_number), not_null(date_key)

Evidence: warehouse/models/gold/government_drafts.sql, warehouse/models/gold/_kprm_work_list.yml, ingestion/sources/kprm_work_list.yaml

## GP-101 gold.institution_openalex `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.institution_openalex` holds: One row per institution OpenAlex places in Poland (register CD-028, CC0): OpenAlex id, ROR id as published, name, type, city and region text, coordinates, all-time works and citation counts at the read, parent ids. Area Poland; no voivodeship is assigned.
- And these declared checks hold: not_null(institution_id), unique(institution_id), not_null(display_name)

Evidence: warehouse/models/gold/institution_openalex.sql, warehouse/models/gold/_openalex.yml, ingestion/sources/openalex.yaml

## GP-102 gold.knf_supervised_entity `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.knf_supervised_entity` holds: Entity table (organisations): one row per entry of the ESMA registers with home member state Poland (register PLG-016, #2994, route 1 of KNF supervised entities), keyed by the ESMA id. LEI where the register gives one (joins GLEIF by LEI; one LEI can sit on a firm's head office, its branches and its other authorisations; entries without an LEI are kept and never matched by name), entity type, office type, status, valid_from (authorisation or notification date), valid_to (withdrawal date). No addresses.
- And these declared checks hold: not_null(entry_id), unique(entry_id), not_null(entity_type_code), not_null(status), not_null(valid_from)

Evidence: warehouse/models/gold/knf_supervised_entity.sql, warehouse/models/gold/_knf_entities.yml, ingestion/sources/knf_entities.yaml

## GP-103 gold.knf_warning `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.knf_warning` holds: Entity table (register entries): one row per entry of the newest copy of the KNF public warning list (register PLG-019), keyed by section_key x lp (the list's own numbering, valid for that copy); date_key = the copy's download date. Legal-basis section, identifier kind, KRS numbers (the only identifier kept), prosecutor's office and level, whether a final ruling is mentioned. Notifications of a suspected offence, not findings; no names, no free text. Terms unresolved: internal only.
- And these declared checks hold: unique, not_null(section_key), not_null(lp), not_null(identifier_kind)

Evidence: warehouse/models/gold/knf_warning.sql, warehouse/models/gold/_knf_warnings.yml, ingestion/sources/knf_warnings.yaml

## GP-104 gold.kpi_dimension `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.kpi_dimension` holds: Catalogue - the dimensions each KPI offers, per measure and source, with members and date range.
- And these declared checks hold: gold_grain, not_null(kpi_key), relationships(kpi_key), not_null(dimension_key), not_null(measure_key), relationships(measure_key)

Evidence: warehouse/models/gold/kpi_dimension.sql, warehouse/models/gold/kpi_dimension.yml

## GP-105 gold.krs_entity `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.krs_entity` holds: One row per KRS number with a current extract in the Open KRS API (Ministry of Justice; terms not established, internal only): register, legal form, registered name, NIP, REGON, LEI (exact KRS match in GLEIF only), seat (voivodeship key of dim_geography, powiat, gmina, town; no street address), registration date, date of the last entry, share capital, main PKD code, liquidation and bankruptcy flags. Selection: the KRS numbers GLEIF lists (entities with an LEI), not the whole register. No natural persons.
- And these declared checks hold: not_null(krs_number), unique(krs_number), not_null(lei_count), not_null(register), accepted_values(register), not_null(name)

Evidence: warehouse/models/gold/krs_entity.sql, warehouse/models/gold/_ms_krs.yml, ingestion/sources/ms_krs.yaml

## GP-106 gold.legal_acts `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.legal_acts` holds: Entity table (documents): one row per act published in Dziennik Ustaw (DU) or Monitor Polski (MP), keyed by its ELI identifier (register PLG-026); date_key = the promulgation date; title, type and status as published. Metadata only: no act texts.
- And these declared checks hold: not_null(eli_id), unique(eli_id), not_null(publisher)

Evidence: warehouse/models/gold/legal_acts.sql, warehouse/models/gold/_eli_pl.yml, ingestion/sources/eli_pl.yaml

## GP-107 gold.nfz_contracts_agreement `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.nfz_contracts_agreement` holds: Gold entity table (register source, docs/gold-coverage.md rule 8): one row per agreement of the NFZ contracts API (register PLS-014) in the landed contract years, keyed by the API's agreement_id (one id per agreement and contract year), every Silver attribute as published: contract year, branch, agreement, technical and origin codes, service type code and name, amount_pln (the agreement's value for the year as NFZ states it, a contract ceiling and not expenditure; null where NFZ publishes none, 0.00 where it publishes 0.00), updated_at and the NFZ provider code. No provider name, NIP, REGON, registry number or place (providers include natural persons). voivodeship_key is the TERC key of the branch's voivodeship. Licence nfz_api_terms_umw (source https://api.nfz.gov.pl/; the data may not be modified).
- And these declared checks hold: unique, not_null(agreement_id), not_null(contract_year), not_null(branch_code), not_null(voivodeship_key), not_null(service_type_code), not_null(provider_code), not_null(updated_at), not_null(raw_sha256)

Evidence: warehouse/models/gold/nfz_contracts_agreement.sql, warehouse/models/gold/_nfz_contracts.yml, ingestion/sources/nfz_contracts.yaml

## GP-108 gold.nfz_contracts_provider `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.nfz_contracts_provider` holds: Gold entity table (register source, docs/gold-coverage.md rule 8): one row per healthcare provider holding an NFZ agreement in the landed contract years, keyed by branch_code x provider_code (NFZ provider codes are per branch), with first and last contract year, contract years and agreements as in silver.nfz_contracts_providers. Known by its NFZ code only: no name, NIP, REGON, registry number or place. voivodeship_key as gold.nfz_contracts_agreement. Licence nfz_api_terms_umw.
- And these declared checks hold: unique, not_null(branch_code), not_null(provider_code), not_null(voivodeship_key), not_null(first_contract_year), not_null(last_contract_year), not_null(agreements)

Evidence: warehouse/models/gold/nfz_contracts_provider.sql, warehouse/models/gold/_nfz_contracts.yml, ingestion/sources/nfz_contracts.yaml

## GP-109 gold.nid_monument_register `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.nid_monument_register` holds: One row per entry (decision) of the NID register of immovable monuments, register book A, in the newest lists: register number, decision date, the objects it covers, the powiat (or the voivodeship when its objects lie in several), localities, date of the list (NID lists on nid.pl; licence unresolved, internal). No address, no owner.
- And these declared checks hold: not_null(register_key), unique(register_key), not_null(geography_key), not_null(objects)

Evidence: warehouse/models/gold/nid_monument_register.sql, warehouse/models/gold/_nid_monuments.yml, ingestion/sources/nid_monuments.yaml

## GP-110 gold.open_data_datasets_pl `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.open_data_datasets_pl` holds: Entity table (catalogue records): one row per dataset of the dane.gov.pl open-data catalogue as harvested by data.europa.eu (register PLG-030, #3263), keyed by the dane.gov.pl dataset number; date_key = the day of its last modification (UTC). Title, publisher (dane.gov.pl institution number and name), periodicity, high-value flag, numbers of themes and distributions, the harvest record's times and the harvest lag in hours (harvest record modified minus dataset modified). Metadata only (CC0, data.europa.eu): no data of the datasets.
- And these declared checks hold: not_null(dataset_number), unique(dataset_number), not_null(date_key)

Evidence: warehouse/models/gold/open_data_datasets_pl.sql, warehouse/models/gold/_dane_gov_pl.yml, ingestion/sources/dane_gov_pl.yaml

## GP-111 gold.parliament_sejm_mps `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.parliament_sejm_mps` holds: Entity table (register): one row per MP of term 10, keyed by the API's MP id; allowlisted fields only (club, constituency, voivodeship, active flag; no names or other personal data).
- And these declared checks hold: unique, not_null(mp_id)

Evidence: warehouse/models/gold/parliament_sejm_mps.sql, warehouse/models/gold/_sejm.yml, ingestion/sources/sejm.yaml

## GP-112 gold.parliament_sejm_prints `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.parliament_sejm_prints` holds: Entity table (documents): one row per print (druk) of the Sejm, terms 9 and 10, keyed by term and print number; date_key = the delivery date; title as published (metadata only).
- And these declared checks hold: unique, not_null(term), not_null(print_number)

Evidence: warehouse/models/gold/parliament_sejm_prints.sql, warehouse/models/gold/_sejm.yml, ingestion/sources/sejm.yaml

## GP-113 gold.parliament_sejm_sitting_days `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.parliament_sejm_sitting_days` holds: Entity table (events): one row per sitting day of the Sejm of the Republic of Poland, terms 9 and 10 (register PLG-024), keyed by term, sitting number and day; date_key = the day; is_held false for days after the build date.
- And these declared checks hold: unique, not_null(term), not_null(date_key)

Evidence: warehouse/models/gold/parliament_sejm_sitting_days.sql, warehouse/models/gold/_sejm.yml, ingestion/sources/sejm.yaml

## GP-114 gold.parliament_sejm_votings `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.parliament_sejm_votings` holds: Entity table (events): one row per voting of the Sejm, terms 9 and 10, keyed by term, sitting number and voting number; date_key = the day of the voting; title, topic and totals as published (empty yes, no and abstain for list and traditional votes; a traditional vote's total_voted, present, not_participating and against_all sent as 0, not counted, are empty too, and so is a present or total_voted of 0 of any kind). Individual MPs' votes are not kept.
- And these declared checks hold: unique, not_null(term), not_null(date_key)

Evidence: warehouse/models/gold/parliament_sejm_votings.sql, warehouse/models/gold/_sejm.yml, ingestion/sources/sejm.yaml

## GP-115 gold.pig_borehole `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.pig_borehole` holds: Gold entity table (register source, #3529): one row per borehole of the PIG-PIB Central Geological Database (CBDG), subsystem boreholes (register PL-ENV-014), keyed by the register's own identifier id_cbdg, at the newest WFS download (snapshot_date). Depth, stratigraphy, drilling purpose and year, elevation, coordinates, location basis, locality, archive, inventory number, core store, geophysics, analyses and studies as published (Polish, with the WFS's English labels). The gmina, powiat and voivodeship as TERC:<code> keys of dim_geography by the build stage's rule (the point in a PRG gmina boundary; '_Z' outside every gmina or on a border between two units of that level). Borehole names are not in Gold. Licence: CC BY 4.0 with PIG-PIB's re-use rules (licence.csv).
- And these declared checks hold: not_null(id_cbdg), unique(id_cbdg), not_null(gmina_key), not_null(powiat_key), not_null(voivodeship_key), not_null(point_lon), not_null(point_lat), not_null(snapshot_date)

Evidence: warehouse/models/gold/pig_borehole.sql, warehouse/models/gold/_pig_boreholes.yml, ingestion/sources/pig_boreholes.yaml

## GP-116 gold.pig_midas_deposit `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.pig_midas_deposit` holds: Gold entity table (register source, #3533): one row per mineral deposit contour of PIG-PIB MIDAS (register PL-ENV-015) at the newest WFS download (snapshot_date), documented deposits (layer deposits) and deposits removed from the balance (layer deposits_removed, archival selection), keyed by layer x objectid as the WFS publishes them; deposit_number is the MIDAS deposit number, repeated on the contours of one deposit (one per field and mineral). Every Silver attribute as published, the centroid and a point on the surface (EPSG:4326). The gmina, powiat and voivodeship as TERC:<code> keys of dim_geography by the rule of gold.pig_borehole (the point on the surface in a PRG gmina boundary; '_Z' outside every gmina or on a border between two units of that level).
- And these declared checks hold: unique, not_null(layer), accepted_values(layer), not_null(objectid), not_null(deposit_number), not_null(gmina_key), not_null(powiat_key), not_null(voivodeship_key), not_null(point_lon), not_null(point_lat), not_null(snapshot_date)

Evidence: warehouse/models/gold/pig_midas_deposit.sql, warehouse/models/gold/_pig_midas.yml, ingestion/sources/pig_midas.yaml

## GP-117 gold.pig_midas_mining_area `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.pig_midas_mining_area` holds: Gold entity table (register source, #3533): one row per mining area contour (obszar górniczy) of PIG-PIB MIDAS (register PL-ENV-015) at the newest WFS download (snapshot_date), current (layer mining_areas, status aktualny) and abolished (layer mining_areas_archival, status zniesiony, archival selection), keyed by layer x contour_id (ID_konturu). Name, register number, legal dates, decisions and their authorities, legal area in m2 as published, GIS area, deposit and mineral, the centroid and a point on the surface. Areas as gold.pig_midas_deposit. Licence as gold.pig_midas_deposit.
- And these declared checks hold: unique, not_null(layer), not_null(contour_id), not_null(gmina_key), not_null(powiat_key), not_null(voivodeship_key), not_null(point_lon), not_null(point_lat), not_null(snapshot_date)

Evidence: warehouse/models/gold/pig_midas_mining_area.sql, warehouse/models/gold/_pig_midas.yml, ingestion/sources/pig_midas.yaml

## GP-118 gold.pig_midas_mining_terrain `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.pig_midas_mining_terrain` holds: Gold entity table (register source, #3533): one row per mining terrain contour (teren górniczy) of PIG-PIB MIDAS (register PL-ENV-015) at the newest WFS download (snapshot_date), current (layer mining_terrains, status aktualny) and abolished (layer mining_terrains_archival, status zniesiony, archival selection), keyed by layer x contour_id (ID_konturu). Same columns, areas and licence as gold.pig_midas_mining_area.
- And these declared checks hold: unique, not_null(layer), not_null(contour_id), not_null(gmina_key), not_null(powiat_key), not_null(voivodeship_key), not_null(point_lon), not_null(point_lat), not_null(snapshot_date)

Evidence: warehouse/models/gold/pig_midas_mining_terrain.sql, warehouse/models/gold/_pig_midas.yml, ingestion/sources/pig_midas.yaml

## GP-119 gold.pkw_elections `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.pkw_elections` holds: Entity table: one row per election and round of the PKW results (register PLG-029), keyed by PKW's site name (sejm2023, pe2024, sejmiki2024, prezydent2025_r1, prezydent2025_r2): type, round, election day, names, files and lists or candidates loaded. Names the election behind a date_key of the pkw blocks.
- And these declared checks hold: not_null(election_key), unique(election_key), not_null(election_date), unique(election_date)

Evidence: warehouse/models/gold/pkw_elections.sql, warehouse/models/gold/_pkw.yml, ingestion/sources/pkw.yaml

## GP-120 gold.dim_age `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.dim_age` holds: Age (Gold redesign P3, #3649) from seed age: one row per age class, the half-open interval [age_from, age_to) in age_unit (Y, M, D; age_to null = open-ended) with a CL_AGE-style key derived from the bounds (Y15T64, Y_LT15, Y_GE65, Y15), and the special members _T (all ages), _Z (no age dimension), _U (age unknown) and _X (not mapped) (is_special), plus an inferred row for each age_key of gold_stage.map_age that the seed does not list (none expected). Classes overlap, so a total over ages comes only from _T. Source codes promote to it through gold_stage.map_age. Tests: age_key_bounds, age_bounds_unique, map_promotion_keys.
- And these declared checks hold: not_null(age_key), unique(age_key), not_null(age_sk), unique(age_sk), accepted_values(age_unit)

Evidence: warehouse/models/gold/poc_dim_age.sql, warehouse/models/gold/_gold.yml

## GP-121 gold.dim_breakdown `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.dim_breakdown` holds: Source combination dimension of the dbt sources (Gold redesign P3 PR 3, #3659; docs/model.md "Source-specific dimensions on subject facts"): one row per distinct breakdown of a dataset of the dbt Gold blocks (dataset_key `<source_system>:<block_id>`, or the finer part of the block the source declares as 'breakdown_dataset' in its registration, starting with `<source_system>:<block_id>:`: un_sdg's measure_key; block_id stays the block), keyed by breakdown_sk (the per-block tables' key), with the codes (and labels, where the build stage gives them) of its slots in the dataset's own order, the conformed sex_key and age_key (_Z no such slot or no measure broken down by it, _T the source's total, _X a code without an exact row of gold_stage.map_sex / map_age) and is_total. Two breakdown texts of one dataset never share a key (unique breakdown_sk: one row per text).
- And these declared checks hold: not_null(breakdown_sk), unique(breakdown_sk), not_null(dataset_key), not_null(sex_key), relationships(sex_key), not_null(sex_sk), not_null(age_key), relationships(age_key), not_null(age_sk), not_null(is_total)
- And test `dim_breakdown_dataset_key` passes: Gold redesign P3 PR 3 (#3659, #3649; docs/model.md "Source-specific dimensions on subject facts", rule 1): the dataset of a combination of gold.dim_breakdown is its block, `<source_system>:<block_id>`, or a part of that block the source declares in its registration ('breakdown_dataset', …
- And test `dim_breakdown_orphans` passes: Gold redesign P3 PR 3 (#3659): every combination of gold.dim_breakdown is the breakdown of a series of gold.dim_series (both are rebuilt per Gold block from the same build stages; the other direction is the relationships test on dim_series.breakdown_sk).
- And test `dim_breakdown_slot_orphans` passes: Gold redesign P3 PR 3 (#3659): a slot code of gold.dim_breakdown with no gold.dim_breakdown_slot row for its dataset and slot (one table's block replacement left the other behind). kpi.py would publish such a combination without that pair, so kpi.orphans() counts the same rows. Fails on any.

Evidence: warehouse/models/gold/poc_dim_breakdown.sql, warehouse/models/gold/_gold.yml

## GP-122 gold.dim_breakdown_member `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.dim_breakdown_member` holds: The members of gold.dim_breakdown (P3 PR 3, #3659): one row per dataset, dimension and code, with member_sk, the label where the build stage gives one, is_total, and the code's row of the promotion map of its slot (promoted_to, conformed_key, match_type: every match type, for browsing; only exact sets the key on gold.dim_breakdown).
- And these declared checks hold: not_null(member_sk), unique(member_sk), not_null(code), not_null(is_total)

Evidence: warehouse/models/gold/poc_dim_breakdown_member.sql, warehouse/models/gold/_gold.yml

## GP-123 gold.dim_breakdown_slot `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.dim_breakdown_slot` holds: The slots of gold.dim_breakdown (P3 PR 3, #3659): one row per dataset_key (the block or its declared part) and slot, with the dimension it holds (the build stage's breakdown key), the conformed dimension it is promoted to (sex, age) and its number of codes. At most eight slots per dataset (tests/dim_breakdown_slots.sql).
- And these declared checks hold: unique, unique, not_null(dataset_key), not_null(slot), not_null(dimension_id)
- And test `dim_breakdown_slot_orphans` passes: Gold redesign P3 PR 3 (#3659): a slot code of gold.dim_breakdown with no gold.dim_breakdown_slot row for its dataset and slot (one table's block replacement left the other behind). kpi.py would publish such a combination without that pair, so kpi.orphans() counts the same rows. Fails on any.
- And test `dim_breakdown_slots` passes: Gold redesign P3 PR 3 (#3659; docs/model.md "Source-specific dimensions on subject facts", rule 3): a dataset of the dbt sources has at most eight breakdown dimensions, the slot columns of gold.dim_breakdown (slot_1_code … slot_8_code). A slot above eight holds codes that dim_breakdown cannot show.

Evidence: warehouse/models/gold/poc_dim_breakdown_slot.sql, warehouse/models/gold/_gold.yml

## GP-124 gold.dim_calendar `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.dim_calendar` holds: Conformed calendar at day grain, 1900–2100: ISO weeks, Polish statutory holidays and working days from 1990, period labels and period-start flags; date_key is the date.
- And these declared checks hold: not_null(date_key), unique(date_key)
- And test `fact_keys` passes: Gold: the column tests of the five frequency facts (not_null series_key, date_key, value; relationships to dim_series, dim_calendar, dim_observation_status), kept after P4 PR 7 (#3665) retired them, over the rows warehouse/facts.py writes as the `curated:` blocks of the subject facts: the Gold …

Evidence: warehouse/models/gold/poc_dim_calendar.sql, warehouse/models/gold/_gold.yml

## GP-125 gold.dim_concept `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.dim_concept` holds: Cross-source concepts, one row per concept_key.
- And these declared checks hold: not_null(concept_key), unique(concept_key), not_null(concept_sk), unique(concept_sk)

Evidence: warehouse/models/gold/poc_dim_concept.sql, warehouse/models/gold/_gold.yml

## GP-126 gold.dim_frequency `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.dim_frequency` holds: SDMX frequency codes, one row per frequency.
- And these declared checks hold: not_null(frequency), unique(frequency), not_null(frequency_sk), unique(frequency_sk)

Evidence: warehouse/models/gold/poc_dim_frequency.sql, warehouse/models/gold/_gold.yml

## GP-127 gold.dim_geography `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.dim_geography` holds: Geography keyed by area: one row per area with the codes each source uses as attributes (iso2, nuts_code, terc_code, bdl_unit_id, wb_code); Polish hierarchy country → makroregion → województwo → region → podregion → powiat → gmina; special members _T, _Z, _U, _X (is_special). Older Polish NUTS codes (seed nuts_pl, D47) are areas of their own outside the hierarchy, linked by nuts_relation and nuts_related_keys only.
- And these declared checks hold: not_null(geography_key), unique(geography_key), not_null(level_name), not_null(geography_sk), unique(geography_sk)
- And test `eurostat_nuts_pl_keys` passes: Seed nuts_pl (D47): a key or related key that is not an area of dim_geography (a podregion or voivodeship renamed or recoded since the seed was checked), or a current NUTS 3 code whose Eurostat name is not the podregion's name (the name rule the map used before D47, now a cross-check).
- And test `gus_dbw_area_current` passes: A row of seed dbw_area (D46) whose area is no longer a current powiat of dim_geography, or whose name is not the name the map generates for that powiat: TERYT changed (1 January), so the row needs a new check.

Evidence: warehouse/models/gold/poc_dim_geography.sql, warehouse/models/gold/_gold.yml

## GP-128 gold.dim_indicator `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.dim_indicator` holds: The indicator dimension (Gold redesign P2, #3633 items 7–8): one row per activated measure of dim_measure plus the special members _Z and _U (is_special), with indicator_sk, the keys of its source and unit (source_sk, unit_sk: the same poc_sk formula as dim_source and dim_unit), its conformed and base unit (unit_map, longest pattern), its frequencies ('|A|Q|') and single frequency (else _U), and its additivity with the basis it was decided on: declared (indicator_additivity), unit_rate (a rate unit is non_additive) or none (unknown). tests/dim_indicator_rows.sql (activated measures + 2), dim_indicator_sum_kpi_additivity.sql (a sum KPI has no non_additive measure), dim_indicator_unknown_share.sql (warn), indicator_additivity_pattern_ties.sql.
- And these declared checks hold: not_null(indicator_sk), unique(indicator_sk), not_null(measure_key), unique(measure_key), not_null(source_sk), relationships(source_sk), not_null(unit_sk), relationships(unit_sk), not_null(frequency), not_null(additivity), accepted_values(additivity), not_null(domain_key), not_null(subject_area), relationships(subject_area) and 4 more
- And test `dim_indicator_kpi_subgroup_subject` passes: Gold redesign P4 (#3670, review of #3669): a KPI's measures sit in the subject area of the KPI's own subgroup_key (gold.kpi -> seed domain subject_area), not only in one subject area together (dim_indicator_kpi_subject.sql).
- And test `dim_indicator_kpi_subject` passes: Gold redesign P4 (#3665 choice 1): all measures of one KPI sit in one subject area, so a KPI of the semantic layer reads one subject fact per frequency. A row returned: a KPI (kpi_keys of gold.dim_indicator) whose measures have two or more subject areas, '_U' (no indicator_subject row) counted as …
- And test `dim_indicator_published_kpi_subject` passes: Gold redesign P4 (#3668 acceptance): a measure of a published KPI has a subject area, so the KPI's subject fact holds all its values. A row returned: an activated measure of gold.dim_indicator whose kpi_keys name a published KPI (gold.kpi status) and whose subject_area is '_U' (no indicator_subject …
- And test `dim_indicator_rows` passes: Gold redesign P2 (#3633 item 7): gold.dim_indicator holds every activated measure of gold.dim_measure once, plus the special members '_Z' and '_U': its row count is the activated rows plus 2. A row returned: the counts differ (a measure missing or repeated, or a special member missing).
- And test `dim_indicator_subject_unassigned` passes: Gold redesign P4 (#3665 choice 1): per source, the activated measures of gold.dim_indicator without a subject area ('_U': no row in warehouse/seed_rows/indicator_subject/<source_system>.csv matches them), with their share.
- And test `dim_indicator_sum_kpi_additivity` passes: Gold redesign P2 (#3633 item 8): a KPI aggregated by sum has no non_additive measure. A sum KPI is one with a kpi_v2_map row of aggregation sum, or one of warehouse/semantic.py SUMS (population, gdp_current_prices, the Gold v1 sums without a kpi_v2_map row); its measures are its …
- And test `dim_indicator_unknown_share` passes: Gold redesign P2 (#3633 item 8): per source, the activated measures of gold.dim_indicator whose additivity is unknown (no declaration in warehouse/seed_rows/indicator_additivity/ and no rate unit), with their share.

Evidence: warehouse/models/gold/poc_dim_indicator.sql, warehouse/models/gold/_gold.yml

## GP-129 gold.dim_measure `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.dim_measure` holds: The measure catalogue: activated measures (from the build stages) and every other block the sources publish or hold (from gold.coverage) with its status.
- And these declared checks hold: not_null(measure_key), unique(measure_key), not_null(dataset_key), not_null(status)
- And test `dim_indicator_rows` passes: Gold redesign P2 (#3633 item 7): gold.dim_indicator holds every activated measure of gold.dim_measure once, plus the special members '_Z' and '_U': its row count is the activated rows plus 2. A row returned: the counts differ (a measure missing or repeated, or a special member missing).
- And test `dim_measure_hand_key_feed` passes: Gold redesign P4 (#3665 choice 4, cross-feed collision rule): a curated hand key never ends `@<frequency>`. A subject fact holds the curated feed (curated:<block model>) and the per-block feed (rule:<source>:<block>) of one dataset side by side; every rule key ends `@<frequency>` …
- And test `indicator_additivity_pattern_ties` passes: indicator_additivity (Gold redesign P2, #3633 item 8): an activated measure matched by two or more indicator_additivity rows of its source with patterns of the same, longest length. gold.dim_indicator takes the longest matching measure_key_pattern (empty = every measure of the source); a tie would …
- And test `indicator_subject_pattern_ties` passes: indicator_subject (Gold redesign P4, #3665 choice 1): an activated measure matched by two or more indicator_subject rows of its source with patterns of the same, longest length. gold.dim_indicator takes the longest matching measure_key_pattern (empty = every measure of the source); a tie would make …
- And test `kpi_keys_match_bridge` passes: Gold redesign P1 (#3609): dim_measure.kpi_keys and gold.bridge_kpi_measure must name the same KPI × measure pairs. The semantic layer filters KPIs by kpi_keys and the export joins the bridge; a difference means a KPI metric and the published file would read different measures.
- And test `kpi_measure_activated` passes: gold.publish joins the facts to poc_dim_measure and gold.bridge_kpi_measure on measure_key (warehouse/kpi.py), and gold.coverage enters poc_dim_measure as activated = false rows. The export is right only while no coverage row can reach a KPI row.

Evidence: warehouse/models/gold/poc_dim_measure.sql, warehouse/models/gold/_gold.yml

## GP-130 gold.dim_observation_status `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.dim_observation_status` holds: Observation status flags, one row per observation_status_key.
- And these declared checks hold: not_null(observation_status_key), unique(observation_status_key), not_null(observation_status_sk), unique(observation_status_sk)
- And test `fact_keys` passes: Gold: the column tests of the five frequency facts (not_null series_key, date_key, value; relationships to dim_series, dim_calendar, dim_observation_status), kept after P4 PR 7 (#3665) retired them, over the rows warehouse/facts.py writes as the `curated:` blocks of the subject facts: the Gold …

Evidence: warehouse/models/gold/poc_dim_observation_status.sql, warehouse/models/gold/_gold.yml

## GP-131 gold.dim_protected_area `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.dim_protected_area` holds: Gold dimension dim_protected_area (Kimball target, docs/model.md; register source, #3662): one row per form of nature protection in GDOŚ's Central Register of Nature Protection Forms (CRFOP, register PL-ENV-017), newest dane.gov.pl export of each form (dataset 471): Natura 2000 sites, national and landscape parks, nature reserves, protected landscape areas, documentation sites, nature-landscape complexes and ecological sites (no nature monuments). Keyed by the INSPIRE identifier CRFOP publishes; CRFOP id and Natura 2000 site code beside it. Name, type, creation date, area in hectares, supervising body, form-specific attributes and the legal-act count as published (an area or buffer area published as 0.0000 is NULL). No geography key: the export names no administrative unit. Licence: CC0 1.0 (licence.csv cc0_gdos_crfop); map data are not a legal determination of the boundaries (GDOŚ).
- And these declared checks hold: not_null(protected_area_sk), unique(protected_area_sk), not_null(crfop_inspire_id), unique(crfop_inspire_id), not_null(crfop_fop_id), unique(crfop_fop_id), not_null(source_system), not_null(form_type), not_null(raw_sha256)

Evidence: warehouse/models/gold/poc_dim_protected_area.sql, warehouse/models/gold/_gdos_crfop.yml, ingestion/sources/gdos_crfop.yaml

## GP-132 gold.dim_series `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.dim_series` holds: One row per time series (measure × geography × breakdown) of the dbt Gold blocks. breakdown_sk is the key of the series' source combination (gold.dim_breakdown; Gold redesign P3 PR 3, #3659); series_key keeps the build stage's breakdown text (poc_series_key()). Grain both ways: series_key unique, and measure × geography (with the source code of an unmatched area) × breakdown_sk unique (tests/dim_series_breakdown_grain.sql). frequency and geography_source_code are the series' smallest, so two builds of the same rows are identical (#3649).
- And these declared checks hold: not_null(series_key), unique(series_key), not_null(breakdown_sk), relationships(breakdown_sk), not_null(measure_key), relationships(measure_key), not_null(geography_key), relationships(geography_key), not_null(sex_key), relationships(sex_key)
- And test `dim_breakdown_orphans` passes: Gold redesign P3 PR 3 (#3659): every combination of gold.dim_breakdown is the breakdown of a series of gold.dim_series (both are rebuilt per Gold block from the same build stages; the other direction is the relationships test on dim_series.breakdown_sk).
- And test `dim_series_breakdown_grain` passes: Gold redesign P3 PR 3 (#3659; docs/model.md "Source-specific dimensions on subject facts", rule 1): dim_series has one row per measure × geography (with the source code of an unmatched area, as in series_key) × breakdown_sk, the grain series_key has, checked the other way.
- And test `fact_keys` passes: Gold: the column tests of the five frequency facts (not_null series_key, date_key, value; relationships to dim_series, dim_calendar, dim_observation_status), kept after P4 PR 7 (#3665) retired them, over the rows warehouse/facts.py writes as the `curated:` blocks of the subject facts: the Gold …
- And test `kpi_geography_unmatched` passes: KPI values of the curated feed (the Gold build stages of a frequency with a fact word, below: the rows warehouse/facts.py writes as the `curated:` blocks of the subject facts; P4 PR 7, #3665): the total-series observations of a published KPI's measures (gold.bridge_kpi_measure) that gold.publish …
- And test `kpi_value_range` passes: KPI values (Gold redesign P1, #3609): every value of a KPI defined in the semantic layer (a metric under semantic_models/kpi/, found through its meta kpi_key) lies within the plausible range for its KPI, source and measure.

Evidence: warehouse/models/gold/poc_dim_series.sql, warehouse/models/gold/_gold.yml

## GP-133 gold.dim_sex `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.dim_sex` holds: Sex (SDMX CL_SEX) from seed sex: F, M, _O (other) and the special members _T, _Z, _U and _X (not mapped; P3, #3649) (is_special), plus an inferred row for each sex_key of dim_series that the seed does not list (none expected). Source codes promote to it through gold_stage.map_sex.
- And these declared checks hold: not_null(sex_key), unique(sex_key), not_null(sex_sk), unique(sex_sk)

Evidence: warehouse/models/gold/poc_dim_sex.sql, warehouse/models/gold/_gold.yml

## GP-134 gold.dim_source `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.dim_source` holds: The platform's sources from seed source (source.csv), plus the special member _U (unknown) and an inferred row for each source_system of an activated measure that source.csv does not list. catalog/dim_source.parquet takes the seed's rows and the columns before source_sk only (warehouse/publish.py).
- And these declared checks hold: not_null(source_system), unique(source_system), not_null(register_id), unique(register_id), not_null(source_sk), unique(source_sk)

Evidence: warehouse/models/gold/poc_dim_source.sql, warehouse/models/gold/_gold.yml

## GP-135 gold.dim_unit `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.dim_unit` holds: Units of measure as the sources name them (unit_key = the source's code, as published), with the conformed unit of seeds/unit_map.csv (D33): conformed_unit_key (a unit.csv key) and mapped = true when every source of the code maps it to one unit without a measure pattern; otherwise null, false and the source's own name.
- And these declared checks hold: not_null(unit_key), unique(unit_key), not_null(unit_sk), unique(unit_sk)

Evidence: warehouse/models/gold/poc_dim_unit.sql, warehouse/models/gold/_gold.yml

## GP-136 gold.measure_catalog `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.measure_catalog` holds: The measure catalogue read by zohelo-bi: every row of dim_measure with its bilingual names from measure_name (O47); name_pl, name_en and name_unclear are null for a measure without a reviewed name. A leaf, so a names pull request rebuilds this table only (warehouse/changed.py).
- And these declared checks hold: not_null(measure_key), unique(measure_key), not_null(status), not_null(name_en)

Evidence: warehouse/models/gold/poc_measure_catalog.sql, warehouse/models/gold/_gold.yml

## GP-137 gold.measure_dimensions `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.measure_dimensions` holds: Which dimensions each activated measure offers (geography levels, time, breakdowns with members). Time members are the measure's frequencies in dim_measure (#3649; tests/dim_series_measure_frequencies.sql warns on the measures whose series stand in two frequencies).
- And these declared checks hold: gold_grain, not_null(measure_key), relationships(measure_key)

Evidence: warehouse/models/gold/poc_measure_dimensions.sql, warehouse/models/gold/_gold.yml

## GP-138 gold.prng_object `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.prng_object` holds: Gold entity table (register source, #3531): one row per named object of the GUGiK state register of geographical names (PRNG, register PL-ENV-002), national part, keyed by the register's own identifier prng_id, at the newest copy of each package (export_date): localities (entity miejscowosci) and physiographic objects (entity obiekty_fizjograficzne). Names and their forms, status, category and kind, parent locality, SIMC id, source document, territory names and gmina codes, coordinates and version dates as published. The gmina, powiat and voivodeship as TERC:<code> keys from the gmina codes of the object's published points, where they agree on one ('_Z' where they do not or where the object has no gmina code). Licence: "Dane są dostępne bezpłatnie i do dowolnego wykorzystania" (PRNG page; licence.csv), attribution "Źródło: GUGiK, PRNG".
- And these declared checks hold: not_null(prng_id), unique(prng_id), not_null(entity), not_null(name), not_null(gmina_count), not_null(gmina_key), not_null(powiat_key), not_null(voivodeship_key), not_null(export_date)

Evidence: warehouse/models/gold/prng_object.sql, warehouse/models/gold/_gugik_prng.yml, ingestion/sources/gugik_prng.yaml

## GP-139 gold.radon_institution `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.radon_institution` holds: One row per institution of the higher education and science system in POL-on (RAD-on, OPI PIB; terms not established, internal only), keyed by POL-on's id: name, REGON, NIP, KRS, kind, university or science-institution type, status (is_operating), start and liquidation dates, voivodeship (geography_key of dim_geography), town, supervising institution. No natural persons.
- And these declared checks hold: not_null(institution_uuid), unique(institution_uuid), not_null(name), not_null(is_operating)

Evidence: warehouse/models/gold/radon_institution.sql, warehouse/models/gold/_radon.yml, ingestion/sources/radon.yaml

## GP-140 gold.radon_study_programme `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.radon_study_programme` holds: One row per study programme in POL-on (RAD-on, OPI PIB; internal only), keyed by POL-on's id: level, profile, ISCED field, status, leading institution (institution_uuid of radon_institution) and its voivodeship, number of launches.
- And these declared checks hold: not_null(course_uuid), unique(course_uuid)

Evidence: warehouse/models/gold/radon_study_programme.sql, warehouse/models/gold/_radon.yml, ingestion/sources/radon.yaml

## GP-141 gold.rspo_institution `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.rspo_institution` holds: One row per RSPO number listed in any yearly list 2020-2025: attributes of the newest list that holds it (type, unit kind, public status, governing-body type and class, TERYT codes, pupils, classes, teachers), the years it is listed and whether the newest list holds it. No name, address, contact, REGON or governing-body identity.
- And these declared checks hold: not_null(rspo_number), unique(rspo_number), not_null(geography_key), not_null(institution_type_id), not_null(public_status_id), not_null(governing_body_class), not_null(raw_sha256)

Evidence: warehouse/models/gold/rspo_institution.sql, warehouse/models/gold/_rspo.yml, ingestion/sources/rspo.yaml

## GP-142 gold.sdds_release `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.sdds_release` holds: Entity table (release calendar events): one row per expected release of the NBP (register TP-012) and the Ministry of Finance (TP-013) in the SDDS advance release calendar of Poland, keyed by release_key = category x reference_period x release_date. Each release year comes from one workbook (that year's calendar when held, else the newest one listing the year). Publisher, table, category, reference period with frequency, start and end, the month column, last update, check_status (slips kept and flagged, not counted in the build stage), copy_date. GUS rows of the workbook are left out. Terms: GUS copyright terms, source required.
- And these declared checks hold: unique, not_null(release_key), not_null(release_date), not_null(publisher), accepted_values(publisher), not_null(category), not_null(check_status)

Evidence: warehouse/models/gold/sdds_release.sql, warehouse/models/gold/_sdds_calendar.yml, ingestion/sources/sdds_calendar.yaml

## GP-143 gold.indicator_additivity `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.indicator_additivity` holds: Declared additivity of measures (Gold redesign P2, #3633 item 8): source_system, a LIKE pattern on measure_key (empty = every measure of the source; the longest matching pattern wins, test indicator_additivity_pattern_ties), additivity and the evidence for it. Read by gold.dim_indicator.
- And these declared checks hold: unique, not_null(source_system), relationships(source_system), not_null(additivity), accepted_values(additivity), not_null(evidence)
- And test `indicator_additivity_pattern_ties` passes: indicator_additivity (Gold redesign P2, #3633 item 8): an activated measure matched by two or more indicator_additivity rows of its source with patterns of the same, longest length. gold.dim_indicator takes the longest matching measure_key_pattern (empty = every measure of the source); a tie would …

Evidence: warehouse/models/gold/seed_rows/indicator_additivity.sql, warehouse/models/gold/seed_rows/_seed_rows.yml

## GP-144 gold.indicator_subject `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.indicator_subject` holds: Subject-area assignment of measures (Gold redesign P4, #3665 choice 1): source_system, a LIKE pattern on measure_key (empty = every measure of the source; the longest matching pattern wins, test indicator_subject_pattern_ties), the domain_key of seeds/domain.csv (a group or subgroup row with a subject_area; test indicator_subject_domain) and the evidence for it. Read by gold.dim_indicator; the per-block writer reads the same rows for gold.<source>_measures (P4 PR 4).
- And these declared checks hold: unique, not_null(source_system), relationships(source_system), not_null(domain_key), relationships(domain_key), not_null(evidence)
- And test `indicator_subject_domain` passes: indicator_subject (Gold redesign P4, #3668): a row's domain_key is a group or subgroup of seeds/domain.csv, which names the subject area; a domain row (no subject area) or an unknown key would leave the measure without one. A row returned: name the group or subgroup the measure belongs to.
- And test `indicator_subject_pattern_ties` passes: indicator_subject (Gold redesign P4, #3665 choice 1): an activated measure matched by two or more indicator_subject rows of its source with patterns of the same, longest length. gold.dim_indicator takes the longest matching measure_key_pattern (empty = every measure of the source); a tie would make …

Evidence: warehouse/models/gold/seed_rows/indicator_subject.sql, warehouse/models/gold/seed_rows/_seed_rows.yml

## GP-145 gold.kpi `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.kpi` holds: KPI concepts (names, unit, subgroup, default frequency, status, definitions), one row per kpi_key.
- And these declared checks hold: gold_grain
- And test `dim_indicator_kpi_subgroup_subject` passes: Gold redesign P4 (#3670, review of #3669): a KPI's measures sit in the subject area of the KPI's own subgroup_key (gold.kpi -> seed domain subject_area), not only in one subject area together (dim_indicator_kpi_subject.sql).
- And test `dim_indicator_published_kpi_subject` passes: Gold redesign P4 (#3668 acceptance): a measure of a published KPI has a subject area, so the KPI's subject fact holds all its values. A row returned: an activated measure of gold.dim_indicator whose kpi_keys name a published KPI (gold.kpi status) and whose subject_area is '_U' (no indicator_subject …
- And test `kpi_geography_unmatched` passes: KPI values of the curated feed (the Gold build stages of a frequency with a fact word, below: the rows warehouse/facts.py writes as the `curated:` blocks of the subject facts; P4 PR 7, #3665): the total-series observations of a published KPI's measures (gold.bridge_kpi_measure) that gold.publish …

Evidence: warehouse/models/gold/seed_rows/kpi.sql, warehouse/models/gold/seed_rows/_seed_rows.yml

## GP-146 gold.kpi_measure `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.kpi_measure` holds: Which source measures feed each KPI concept, with priority.
- And these declared checks hold: gold_grain
- And test `nfz_services_gold_benefits` passes: NFZ services: (1) every benefit with a published Polish whole-year number of hospitalisations in silver.nfz_services_basic_data has that series in gold.build_nfz_services, and (2) every JGP group of poc_nfz_services_detail() (the KPI groups) is loaded in Silver, so a product code that NFZ retires …

Evidence: warehouse/models/gold/seed_rows/kpi_measure.sql, warehouse/models/gold/seed_rows/_seed_rows.yml

## GP-147 gold.kpi_v2_map `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.kpi_v2_map` holds: zohelo-bi first slice (published contract v2): one row per v2 KPI key and source that publishes it (O31), with the concept that feeds it (empty when none yet), the source measures, what the source offers, aggregation, polarity and status. tests/kpi_v2_map_keys.sql checks one row per key and source and one concept per v2 key (and the reverse).
- And these declared checks hold: not_null(v2_key), not_null(source_key), relationships(source_key), relationships(concept_key), not_null(aggregation), accepted_values(aggregation), not_null(polarity), accepted_values(polarity), not_null(status), accepted_values(status)
- And test `dim_indicator_sum_kpi_additivity` passes: Gold redesign P2 (#3633 item 8): a KPI aggregated by sum has no non_additive measure. A sum KPI is one with a kpi_v2_map row of aggregation sum, or one of warehouse/semantic.py SUMS (population, gdp_current_prices, the Gold v1 sums without a kpi_v2_map row); its measures are its …
- And test `kpi_v2_map_keys` passes: kpi_v2_map (O31): one row per v2 key and source; a v2 key is fed by one concept and a concept feeds one v2 key (published contract v2). Returns the offending keys.

Evidence: warehouse/models/gold/seed_rows/kpi_v2_map.sql, warehouse/models/gold/seed_rows/_seed_rows.yml

## GP-148 gold.licence `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.licence` holds: Licences and attribution texts of the sources, one row per licence_key.
- And these declared checks hold: not_null(licence_key), unique(licence_key)

Evidence: warehouse/models/gold/seed_rows/licence.sql, warehouse/models/gold/seed_rows/_seed_rows.yml

## GP-149 gold.measure_name `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.measure_name` holds: Bilingual measure names (O47): one row per measure_key of gold.dim_measure that the batch-labels.yml run named, written by its step collect (ops/measure_names.py) into the measure's source file and reviewed in that pull request. unclear marks names given for an opaque source label. Joined to dim_measure in gold.measure_catalog.
- And these declared checks hold: not_null(measure_key), unique(measure_key), relationships(measure_key), not_null(name_pl), not_null(name_en), not_null(unclear)

Evidence: warehouse/models/gold/seed_rows/measure_name.sql, warehouse/models/gold/seed_rows/_seed_rows.yml

## GP-150 gold.source `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.source` holds: Sources (source_key is the source_system id) with register entry, publisher, family and licence, one row per source.
- And these declared checks hold: not_null(source_key), unique(source_key), not_null(register_id), unique(register_id), relationships(licence_key)

Evidence: warehouse/models/gold/seed_rows/source.sql, warehouse/models/gold/seed_rows/_seed_rows.yml

## GP-151 gold.unit `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.unit` holds: Units of the KPIs (docs/playbook.md "Units", decision D33). base_unit_key and factor make the scale machine-readable: one unit is `factor` base units (exact decimal; mln_pln = 1000000 pln, ha = 10000 m2). Rates, indices and balances are their own base with factor 1; the per-cent units share the base pct.
- And these declared checks hold: not_null(unit_key), unique(unit_key), not_null(base_unit_key), relationships(base_unit_key), not_null(factor)

Evidence: warehouse/models/gold/seed_rows/unit.sql, warehouse/models/gold/seed_rows/_seed_rows.yml

## GP-152 gold.unit_decimals `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.unit_decimals` holds: Decimals to show per unit (published contract v2 catalog.json units[].decimals).
- And these declared checks hold: not_null(unit_key), unique(unit_key), relationships(unit_key), not_null(decimals)

Evidence: warehouse/models/gold/seed_rows/unit_decimals.sql, warehouse/models/gold/seed_rows/_seed_rows.yml

## GP-153 gold.unit_map `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.unit_map` holds: Source unit codes (build stage unit_code, as published) → unit.csv unit_key (D33). measure_key_pattern (a LIKE pattern, empty = every measure of the code) maps a code whose meaning depends on the measure: World Bank WDI publishes the unit only in the indicator name ("as named"), GUS BDL "-" is dimensionless; the longest matching pattern wins. A code without a row stays as published and is reported (dim_unit `mapped`, test kpi_unit_unmapped).
- And these declared checks hold: unique, not_null(source_system), not_null(unit_code), not_null(unit_key), relationships(unit_key)
- And test `unit_map_pattern_ties` passes: unit_map.csv (decision D33): a KPI measure whose unit code is matched by two or more unit_map rows with patterns of the same, longest length. gold.bridge_kpi_measure takes the longest matching measure_key_pattern; a tie would make the source unit depend on row order.
- And test `uzp_bzp_currency_unmapped` passes: uzp_bzp: currencies of valued result notices without a unit_map row of the source. gold.build_uzp_bzp leaves their contract values out (it emits a currency measure only with a mapped unit), so a new currency code is listed here on every build until its unit and unit_map rows are added.

Evidence: warehouse/models/gold/seed_rows/unit_map.sql, warehouse/models/gold/seed_rows/_seed_rows.yml

## GP-154 gold.senate_sitting_days `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.senate_sitting_days` holds: Entity table (events): one row per sitting day of the Senate of the Republic of Poland, term XI (register PLG-025, route O50), keyed by the Senate's sitting id and the day number; date_key = the day's date; status as printed, the votes its page lists. Planned sittings are not here.
- And these declared checks hold: unique, not_null(sitting_id), not_null(date_key)

Evidence: warehouse/models/gold/senate_sitting_days.sql, warehouse/models/gold/_senat.yml, ingestion/sources/senat.yaml

## GP-155 gold.senate_votes `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.senate_votes` holds: Entity table (events): one row per vote of the Senate of the Republic of Poland, term XI, keyed by the Senate's vote id; date_key = the sitting day's date; subject and subtitle as printed (metadata, no texts of bills); totals as printed (empty while the vote's page is not read). Individual senators' marks are in silver.senat_senator_votes.
- And these declared checks hold: not_null(vote_id), unique(vote_id), not_null(date_key)

Evidence: warehouse/models/gold/senate_votes.sql, warehouse/models/gold/_senat.yml, ingestion/sources/senat.yaml

## GP-156 gold.ted_notice `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.ted_notice` holds: Entity table: one row per TED notice of Polish buyers, keyed by the TED publication number; publication day as date_key, voivodeship keys of the Polish buyers, codes and the estimated value with its currency as published (silver.ted_notices); no buyer names (not requested). Licence unresolved: internal.
- And these declared checks hold: not_null(publication_number), unique(publication_number), not_null(date_key)

Evidence: warehouse/models/gold/ted_notice.sql, warehouse/models/gold/_ted_notices.yml, ingestion/sources/ted_notices.yaml

## GP-157 gold.teryt_locality `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.teryt_locality` holds: Gold entity table (register source, #1192): one row per locality record of the TERYT SIMC catalogue, official variant (register PLS-007), keyed by the register's own identifier simc_code (SYM), at the newest catalogue state. Name, RM locality type code, MZ flag (has_common_name) and the basic locality of a part (SYMPOD) as published; the gmina, powiat and voivodeship as TERC:<code> keys of dim_geography, mapped by code ('_X' when TERC does not hold the code). Licence open_data_act_teryt (licence.csv).
- And these declared checks hold: not_null(simc_code), unique(simc_code), not_null(source_version), not_null(gmina_key), not_null(powiat_key), not_null(voivodeship_key), not_null(name_pl)

Evidence: warehouse/models/gold/teryt_locality.sql, warehouse/models/gold/_gus_teryt.yml, ingestion/sources/gus_teryt.yaml

## GP-158 gold.topic_daily `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.topic_daily` holds: Topic heat per day (O32): signals (news, volume, attention, tone), their robust z-scores against the topic's trailing 90 days, the release bonus and the heat score; settings in warehouse.yaml `topics:`.
- And these declared checks hold: unique, not_null(topic_key), relationships(topic_key), not_null(day), not_null(headlines)

Evidence: warehouse/models/gold/topics/topic_daily.sql, warehouse/models/gold/topics/_topics.yml

## GP-159 gold.topic_matches `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.topic_matches` holds: Headlines matched to topics (O32, docs/topics.md): one row per headline × topic, with the strongest matching dictionary row (pattern, weight), every row that hit (patterns) and the publication day in Warsaw.
- And these declared checks hold: unique, not_null(headline_id), relationships(headline_id), not_null(topic_key), relationships(topic_key), not_null(day), not_null(pattern)

Evidence: warehouse/models/gold/topics/topic_matches.sql, warehouse/models/gold/topics/_topics.yml

## GP-160 gold.topic_quality `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.topic_quality` holds: Topics quality checks on the run day (O32, docs/topics.md, Quality checks): feed freshness per outlet, matched share, topics without signals, stale GDELT or Wikipedia signals, unmatched headlines; status ok / warn / fail. tests/topic_quality.sql fails the build on a fail row, tests/topic_quality_warn.sql warns.
- And these declared checks hold: unique, not_null(check_key), not_null(status), accepted_values(status)
- And test `topic_quality` passes: Topics quality (docs/topics.md, Quality checks): the build fails on a gold.topic_quality row with status fail (a feed silent for 7 days, an active topic without signals). Warn rows: tests/topic_quality_warn.sql.
- And test `topic_quality_warn` passes: Topics quality warnings (docs/topics.md, Quality checks): a feed silent for 48 hours, matched share outside its range, stale GDELT or Wikipedia signals. The build warns, it does not fail.

Evidence: warehouse/models/gold/topics/topic_quality.sql, warehouse/models/gold/topics/_topics.yml

## GP-161 gold.topic_rank `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.topic_rank` holds: Topic ranking per period (day, week, month, quarter, year) on the run day (O32): rank, score, matched headlines, trend against the previous window and the mean z-scores behind the score.
- And these declared checks hold: unique, unique, not_null(period), accepted_values(period), not_null(rank), not_null(topic_key), relationships(topic_key), not_null(score), not_null(trend), accepted_values(trend)

Evidence: warehouse/models/gold/topics/topic_rank.sql, warehouse/models/gold/topics/_topics.yml

## GP-162 gold.transit_routes_gtfs_gdansk `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.transit_routes_gtfs_gdansk` holds: Routes of the ZTM Gdańsk GTFS timetable (PL-ENV-029), newest window of each feed; route_key = 'gtfs_gdansk:<feed>:<route_id>'.
- And these declared checks hold: not_null(route_key), unique(route_key)

Evidence: warehouse/models/gold/transit_routes_gtfs_gdansk.sql, warehouse/models/gold/_gtfs_gdansk.yml, ingestion/sources/gtfs_gdansk.yaml

## GP-163 gold.transit_routes_gtfs_krakow `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.transit_routes_gtfs_krakow` holds: Routes of the ZTP Kraków GTFS timetable (PL-ENV-031), newest window of each feed; route_key = 'gtfs_krakow:<feed>:<route_id>'.
- And these declared checks hold: not_null(route_key), unique(route_key)

Evidence: warehouse/models/gold/transit_routes_gtfs_krakow.sql, warehouse/models/gold/_gtfs_krakow.yml, ingestion/sources/gtfs_krakow.yaml

## GP-164 gold.transit_routes_gtfs_poznan `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.transit_routes_gtfs_poznan` holds: Routes of the ZTM Poznań GTFS timetable (PL-ENV-030), newest window of each feed; route_key = 'gtfs_poznan:<feed>:<route_id>'.
- And these declared checks hold: not_null(route_key), unique(route_key)

Evidence: warehouse/models/gold/transit_routes_gtfs_poznan.sql, warehouse/models/gold/_gtfs_poznan.yml, ingestion/sources/gtfs_poznan.yaml

## GP-165 gold.transit_routes_gtfs_wroclaw `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.transit_routes_gtfs_wroclaw` holds: Routes of the Wrocław public transport GTFS timetable (PL-ENV-032), newest window of each feed; route_key = 'gtfs_wroclaw:<feed>:<route_id>'.
- And these declared checks hold: not_null(route_key), unique(route_key)

Evidence: warehouse/models/gold/transit_routes_gtfs_wroclaw.sql, warehouse/models/gold/_gtfs_wroclaw.yml, ingestion/sources/gtfs_wroclaw.yaml

## GP-166 gold.transit_stops_gtfs_gdansk `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.transit_stops_gtfs_gdansk` holds: Stops of the ZTM Gdańsk GTFS timetable (PL-ENV-029), newest window of each feed; stop_key = 'gtfs_gdansk:<feed>:<stop_id>'. city_geography_key is the city that publishes the feed, not the stop's own gmina.
- And these declared checks hold: not_null(stop_key), unique(stop_key)

Evidence: warehouse/models/gold/transit_stops_gtfs_gdansk.sql, warehouse/models/gold/_gtfs_gdansk.yml, ingestion/sources/gtfs_gdansk.yaml

## GP-167 gold.transit_stops_gtfs_krakow `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.transit_stops_gtfs_krakow` holds: Stops of the ZTP Kraków GTFS timetable (PL-ENV-031), newest window of each feed; stop_key = 'gtfs_krakow:<feed>:<stop_id>'. city_geography_key is the city that publishes the feed, not the stop's own gmina.
- And these declared checks hold: not_null(stop_key), unique(stop_key)

Evidence: warehouse/models/gold/transit_stops_gtfs_krakow.sql, warehouse/models/gold/_gtfs_krakow.yml, ingestion/sources/gtfs_krakow.yaml

## GP-168 gold.transit_stops_gtfs_poznan `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.transit_stops_gtfs_poznan` holds: Stops of the ZTM Poznań GTFS timetable (PL-ENV-030), newest window of each feed; stop_key = 'gtfs_poznan:<feed>:<stop_id>'. city_geography_key is the city that publishes the feed, not the stop's own gmina.
- And these declared checks hold: not_null(stop_key), unique(stop_key)

Evidence: warehouse/models/gold/transit_stops_gtfs_poznan.sql, warehouse/models/gold/_gtfs_poznan.yml, ingestion/sources/gtfs_poznan.yaml

## GP-169 gold.transit_stops_gtfs_wroclaw `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.transit_stops_gtfs_wroclaw` holds: Stops of the Wrocław public transport GTFS timetable (PL-ENV-032), newest window of each feed; stop_key = 'gtfs_wroclaw:<feed>:<stop_id>'. city_geography_key is the city that publishes the feed, not the stop's own gmina.
- And these declared checks hold: not_null(stop_key), unique(stop_key)

Evidence: warehouse/models/gold/transit_stops_gtfs_wroclaw.sql, warehouse/models/gold/_gtfs_wroclaw.yml, ingestion/sources/gtfs_wroclaw.yaml

## GP-170 gold.uokik_decision `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.uokik_decision` holds: Entity table (documents): one row per decision of the President of UOKiK in the decisions database (register PLG-020; concentration decisions of PLG-021 flagged by is_concentration), keyed by the view entry's @unid; date_key = the decision date. Number (null when the view gives none), department signature and year as the index gives them, and every subject-area category that lists the decision (categories, joined with " | "); two numbers, dates or years for one unid fail the unique test; no party names (a party can be a natural person) and no enterprise identifiers (the index has none). Terms unresolved: internal only.
- And these declared checks hold: not_null(unid), unique(unid), not_null(decision_year), not_null(categories)

Evidence: warehouse/models/gold/uokik_decision.sql, warehouse/models/gold/_uokik_decisions.yml, ingestion/sources/uokik_decisions.yaml

## GP-171 gold.uzp_bzp_notice `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.uzp_bzp_notice` holds: Entity table: one row per BZP contract or result notice published from 2026-01-01, keyed by the BZP notice number; publication day as date_key, the contracting authority's voivodeship as geography_key, codes, contract and estimated values with their currency as published (silver.uzp_bzp_notices). Licence unresolved: internal.
- And these declared checks hold: not_null(notice_number), unique(notice_number), not_null(date_key), not_null(geography_key)

Evidence: warehouse/models/gold/uzp_bzp_notice.sql, warehouse/models/gold/_uzp_bzp.yml, ingestion/sources/uzp_bzp.yaml

## GP-172 gold.wody_polskie_apgw_groundwater_body `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.wody_polskie_apgw_groundwater_body` holds: Gold entity table (register source, #3535): one row per groundwater body (JCWPd) of Wody Polskie aPGW (register PL-ENV-013), keyed by plan_cycle x jcwpd_code, every Silver attribute as published (number, EU code, published area km², river basin district code and the published names of districts, water regions, RZGW and balance areas). No territory key: the database publishes none for a JCWPd. Licence as gold.wody_polskie_apgw_surface_water_body.
- And these declared checks hold: unique, not_null(plan_cycle), not_null(jcwpd_code), not_null(edition_date), not_null(raw_sha256)

Evidence: warehouse/models/gold/wody_polskie_apgw_groundwater_body.sql, warehouse/models/gold/_wody_polskie_apgw.yml, ingestion/sources/wody_polskie_apgw.yaml

## GP-173 gold.wody_polskie_apgw_planning_unit `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.wody_polskie_apgw_planning_unit` holds: Gold entity table (register source, #3535): one row per planning unit of Wody Polskie aPGW (register PL-ENV-013): river basin districts, water regions and RZGW areas, keyed by plan_cycle x unit_kind x unit_code, every Silver attribute as published (EU code, names, parents, covered units as published lists, competent authorities, area km²). Hydrographic units, no TERYT key. Licence as gold.wody_polskie_apgw_surface_water_body.
- And these declared checks hold: unique, not_null(plan_cycle), not_null(unit_kind), accepted_values(unit_kind), not_null(unit_code), not_null(edition_date), not_null(raw_sha256)

Evidence: warehouse/models/gold/wody_polskie_apgw_planning_unit.sql, warehouse/models/gold/_wody_polskie_apgw.yml, ingestion/sources/wody_polskie_apgw.yaml

## GP-174 gold.wody_polskie_apgw_surface_water_body `observed`
- Given its Silver and seed inputs
- When the dbt Gold build runs
- Then `gold.wody_polskie_apgw_surface_water_body` holds: Gold entity table (register source, #3535): one row per surface water body (JCWP) of the Wody Polskie spatial database of the update of the river basin management plans (aPGW, register PL-ENV-013), keyed by plan_cycle x jcwp_code, every Silver attribute as published (status markers '-909' / '-907' kept as text). voivodeship_key is the TERC key of the one voivodeship the published list names; '_Z' when it names two or more, or none (voivodeship_count); '_X' when the map does not hold the code. Powiats and gminas as the published lists. Licence cc_by_4_0_wody_polskie_apgw (open-conditional); attribution "Źródło: Państwowe Gospodarstwo Wodne Wody Polskie, Baza danych przestrzennych aPGW (2023), dane.gov.pl" with the date produced and the date obtained.
- And these declared checks hold: unique, not_null(plan_cycle), not_null(jcwp_code), not_null(category), accepted_values(category), not_null(voivodeship_count), not_null(voivodeship_key), not_null(edition_date), not_null(raw_sha256)

Evidence: warehouse/models/gold/wody_polskie_apgw_surface_water_body.sql, warehouse/models/gold/_wody_polskie_apgw.yml, ingestion/sources/wody_polskie_apgw.yaml

## GP-175 gold_stage.build_arimr_payments `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_arimr_payments` holds: Build stage — ARiMR direct-payment statistics (register PLS-034): applications for area payments, decisions granting them and direct payments paid (PLN) by campaign, Poland and the 16 voivodeships, cumulative as of the newest report holding the campaign; campaigns whose payment window was still open at that date are 'provisional'. Values and units as published.
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(observation_status_key), accepted_values(observation_status_key)
- And test `arimr_payments_value_range` passes: ARiMR direct-payment statistics (gold.build_arimr_payments): every value lies within a plausible range for its measure; Poland is the largest area. Report of 30.09.2026 (probe 43345651745): amount paid, highest campaign 2022 = 16,858,050,328 PLN; applications 2021 = 1,282,582; decisions 2021 = …

Evidence: warehouse/models/gold_stage/poc_build_arimr_payments.sql, warehouse/models/gold/_arimr_payments.yml

## GP-176 gold_stage.build_barometr_zawodow `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_barometr_zawodow` holds: Build stage — Barometr Zawodów (register PLS-030), block forecast: the number of occupations an edition's posters put in each forecast category (deficyt, rownowaga, nadwyzka), for Poland and the 16 voivodeships, per forecast year; counts of published forecast classifications, not observations of the labour market (the occupation-level forecasts stay in silver.barometr_zawodow_forecasts); licence unresolved (internal).
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_barometr_zawodow.sql, warehouse/models/gold/_barometr_zawodow.yml

## GP-177 gold_stage.build_bdl `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_bdl` holds: Build stage — GUS BDL observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_bdl.sql, warehouse/models/gold/_gold.yml

## GP-178 gold_stage.build_bis `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_bis` holds: Build stage — BIS Data Portal: central bank policy rates and effective exchange rates (monthly), residential property prices, total credit as a percentage of GDP, credit-to-GDP gaps and debt service ratios (quarterly); the series of macro poc_bis_measures, each its own measure, for every country the BIS publishes and the euro area. Values and BIS unit codes as published.
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key)

Evidence: warehouse/models/gold_stage/poc_build_bis.sql, warehouse/models/gold/_bis.yml

## GP-179 gold_stage.build_cckp_era5 `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_cckp_era5` holds: Build stage — World Bank CCKP ERA5 0.25-degree (register GL-036), block era5: mean air temperature (degC) and precipitation total (mm), monthly and annual as separate measures, for countries and territories (ISO3) and Poland's 16 voivodeships (stated CCKP code map); reanalysis estimates as published; licence cc_by_4_0_cckp_era5.
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_cckp_era5.sql, warehouse/models/gold/_cckp_era5.yml

## GP-180 gold_stage.build_ceidg `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_ceidg` holds: Build stage — CEIDG (register PLG-014), block entries: counts of CEIDG entries for Poland and the 16 voivodeships, all statuses and each of the five, one snapshot a read day (daily frequency). Values as the API counts them, unit entries; no_match answers are not loaded; licence unresolved (internal).
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_ceidg.sql, warehouse/models/gold/_ceidg.yml

## GP-181 gold_stage.build_cepik `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_cepik` holds: Build stage — CEPiK (register PL-ENV-024): vehicles registered per month, Poland and the 16 voivodeships (totals) and Poland by vehicle type (breakdown vehicle_type), one measure cepik:vehicle_registrations:vehicles, frequency M, values as published (vehicles). Voivodeship rows of a month printed out of order are left out.
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key)

Evidence: warehouse/models/gold_stage/poc_build_cepik.sql, warehouse/models/gold/_cepik.yml

## GP-182 gold_stage.build_cez_care_reports `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_cez_care_reports` holds: Build stage — Centrum e-Zdrowia / Ministry of Health statements (register PLS-040; licence CC0 1.0), one measure per table column (measure_code <table>_c<column>, unit number as published), frequency A. Block mz06: school nurses' and hygienists' activity in primary and special schools and in all schools (schools, prevention rooms, pupils, pupils covered by fluoride brushing, oral-health and health education, pupils under active care, advice, procedures, sudden illnesses, screening tests, violence diagnosed), by voivodeship and Poland, per school year (date_key = 1 January of the year it starts).
- And these declared checks hold: unique, not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(value), not_null(raw_sha256)

Evidence: warehouse/models/gold_stage/poc_build_cez_care_reports.sql, warehouse/models/gold/_cez_care_reports.yml

## GP-183 gold_stage.build_cez_open_data `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_cez_open_data` holds: Build stage — Centrum e-Zdrowia open data on dane.gov.pl (registers PLS-036, PLS-037, PLS-038; licence CC0 1.0). Block vaccinations: covid_persons = "Liczba osób zaszczepionych przeciw COVID-19 w aptekach", persons vaccinated against COVID-19 in pharmacies by powiat and day of vaccination (D, from 2021-07-01); flu_persons = "Liczba osób zaszczepionych przeciw grypie w aptekach", persons vaccinated against influenza in pharmacies by voivodeship and day (D, season 2022/23); covid_vaccinations, flu_vaccinations = vaccinations ("l_szczepien_p_covid", "l_szczepien_p_grypie") and covid_staff, flu_staff = medical staff who vaccinated ("l_pracowników_szczep_p_*"), by staff type and provider type (pharmacy or other provider), Poland, per year (A, 2020 to 2022).
- And these declared checks hold: unique, not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(value), not_null(raw_sha256)

Evidence: warehouse/models/gold_stage/poc_build_cez_open_data.sql, warehouse/models/gold/_cez_open_data.yml

## GP-184 gold_stage.build_cez_registers `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_cez_registers` holds: Build stage — Centrum e-Zdrowia registers (registers PLS-041, PLS-042, PLS-043), counts of the newest daily export, one date per register (frequency D): active pharmacies by type (Poland, voivodeships, powiats), medicinal products by product type, procedure type and ATC group (Poland; ATC groups not additive), active pharmaceutical wholesalers by type (Poland, voivodeships).
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_cez_registers.sql, warehouse/models/gold/_cez_registers.yml

## GP-185 gold_stage.build_check `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_check` holds: Per activated block — rows, series, unmatched geography, dates, flags; read after every build.
- And these declared checks hold: gold_grain

Evidence: warehouse/models/gold_stage/poc_build_check.sql, warehouse/models/gold/_gold.yml

## GP-186 gold_stage.build_cie_sio `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_cie_sio` holds: Build stage — SIO archival education statistics of cie.gov.pl (register PLS-022): teachers (persons and full-time posts by grade, Poland 2006-2018, voivodeships 2018), schools and pupils 2018 by school type, category, publicness and governing body, graduates 2010-2018 by school type, category and sex. Annual, reference date 30 September; values and units as published.
- And these declared checks hold: not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_cie_sio.sql, warehouse/models/gold/_cie_sio.yml

## GP-187 gold_stage.build_companies_house `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_companies_house` holds: Build stage — UK Companies House Free Company Data Product: companies on the UK register at the end of each month a snapshot was landed for (all, and those whose country of origin is Poland; by company status and by company category, one at a time), and the companies incorporated in that month that are on the register at its end (UK total; a lower bound of incorporations). Monthly, geography GB, unit companies.
- And these declared checks hold: not_null(measure_key), accepted_values(measure_key), not_null(date_key), not_null(value)
- And test `companies_house_snapshot_counts_complete` passes: Companies House (#1502): silver.companies_house_snapshot_counts is complete. The counts of the snapshot Bronze holds add up to Bronze's rows (every company counted once); the grain snapshot_date × country_of_origin × company_category × company_status is unique, its keys other than the country …

Evidence: warehouse/models/gold_stage/poc_build_companies_house.sql, warehouse/models/gold/_companies_house.yml

## GP-188 gold_stage.build_crossref `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_crossref` holds: Gold build stage of Crossref (CD-029): annual works with affiliation text naming Poland or Polska (lower bound; can match foreign addresses), total and by type, publisher and funder (funder: at most the 1,000 most frequent per year) (block works_pl, unit works as published). Grain: measure_key × breakdown × date_key.
- And these declared checks hold: unique

Evidence: warehouse/models/gold_stage/poc_build_crossref.sql, warehouse/models/gold/_crossref.yml

## GP-189 gold_stage.build_dane_gov_pl `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_dane_gov_pl` holds: Build stage - the dane.gov.pl catalogue as harvested by data.europa.eu, Poland, monthly (M): datasets by the month of their last modification and distributions by the month of theirs, in total, by publisher (dane.gov.pl institution number) and by EU data theme (one measure_key per count and breakdown). The state of the catalogue on the download date (a dataset modified again moves to the newer month); the download month is provisional; only months with a count have a row.
- And these declared checks hold: unique, not_null(measure_key), not_null(frequency), accepted_values(frequency), not_null(date_key), not_null(geography_key), accepted_values(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_dane_gov_pl.sql, warehouse/models/gold/_dane_gov_pl.yml

## GP-190 gold_stage.build_dbw `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_dbw` holds: Build stage — GUS DBW observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_dbw.sql, warehouse/models/gold/_gold.yml

## GP-191 gold_stage.build_ecb `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_ecb` holds: Build stage — ECB Data Portal observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_ecb.sql, warehouse/models/gold/_gold.yml

## GP-192 gold_stage.build_eea `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_eea` holds: Build stage — EEA greenhouse gas inventory observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_eea.sql, warehouse/models/gold/_gold.yml

## GP-193 gold_stage.build_eli_pl `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_eli_pl` holds: Build stage - ELI Poland, Poland: acts published per month (M) by promulgation date, one measure per journal (eli_pl:acts:acts:DU, eli_pl:acts:acts:MP; never summed), breakdown act type as published, _T = all types (is_total). Journal years with more than 1% undated acts are left out; months that count acts of a year with some undated acts are low_reliability. Only months with an act of the series have a row (no zero filling); the month of the newest download is provisional.
- And these declared checks hold: not_null(measure_key), accepted_values(measure_key), not_null(frequency), accepted_values(frequency), not_null(date_key), not_null(geography_key), accepted_values(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_eli_pl.sql, warehouse/models/gold/_eli_pl.yml

## GP-194 gold_stage.build_entsog `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_entsog` holds: Build stage — ENTSOG Transparency Platform, GAZ-SYSTEM (PL-TSO-0002), Poland: daily physical gas flow in kWh/d as published, entry and exit, every point of the direction (is_total) and per point group (poc_entsog_point_groups, 'unmapped' for an unlisted point); monthly sums in kWh as a second measure_key, only for ended months whose every day is complete. A day is built only when every point-direction that reports in that month has a value (see the model header). observation_status_key 'provisional' when a summed value is Provisional. Licence unresolved: internal only.
- And these declared checks hold: unique, not_null(measure_key), not_null(date_key), not_null(geography_key), accepted_values(geography_key), accepted_values(frequency), not_null(value), accepted_values(observation_status_key), not_null(raw_sha256)
- And test `entsog_gas_day_final` passes: entsog (gold.build_entsog): a daily sum holds only gas days that have ended. GAZ-SYSTEM publishes running values during the gas day (review of #3124: at 03:39 UTC on 16 Nov the trial held gas day 15 Nov, which ran to 05:00 UTC, as complete), so every Silver value behind a daily row, in its scope …
- And test `entsog_value_range` passes: entsog (gold.build_entsog): values lie within a plausible range for their unit, to catch a unit or scale error (Wh read as kWh, a sum over the wrong grain), not small mistakes. Flows are not negative (direction is the sign). Bounds from the Dev trial on the final head (docs/sources/entsog.md).

Evidence: warehouse/models/gold_stage/poc_build_entsog.sql, warehouse/models/gold/_entsog.yml

## GP-195 gold_stage.build_epo_statistics `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_epo_statistics` holds: Build stage — EPO patent statistics (register EX-004), EPO Technology Dashboard: European patent applications and granted European patents by country of residence of the first-named applicant (and the world), by field of technology (world), by field and country, and Poland's applications by NUTS 2 region; annual, 2016-2025 in the 2025 edition. Values and units as published; the newest edition per year; cells without a value are not loaded.
- And these declared checks hold: not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_epo_statistics.sql, warehouse/models/gold/_epo_statistics.yml

## GP-196 gold_stage.build_eurostat `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_eurostat` holds: Build stage — Eurostat observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_eurostat.sql, warehouse/models/gold/_gold.yml

## GP-197 gold_stage.build_faostat `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_faostat` holds: Build stage — FAOSTAT observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_faostat.sql, warehouse/models/gold/_gold.yml

## GP-198 gold_stage.build_findex `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_findex` holds: Build stage — World Bank Global Findex observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_findex.sql, warehouse/models/gold/_gold.yml

## GP-199 gold_stage.build_gddkia_gpr `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gddkia_gpr` holds: Build stage — GDDKiA traffic census GPR (editions 2020/21 and 2025), block sdrr: length-weighted average annual daily traffic of motor vehicles and of trucks, and the length of the measured sections, per road class (national, voivodeship roads), Poland and the 16 voivodeships; annual (date_key = 1 January of the edition year).
- And these declared checks hold: not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_gddkia_gpr.sql, warehouse/models/gold/_gddkia_gpr.yml

## GP-200 gold_stage.build_gddkia_mop `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gddkia_mop` holds: Build stage — rest areas (MOP) and parkings on national roads listed in each monthly edition of GDDKiA's "Tabela MOP istniejące": gddkia_mop:rest_areas:facilities (count, breakdown current_category with _T), Poland and the 16 voivodeships, monthly (date_key = first day of the edition month). Licence unresolved: internal.
- And these declared checks hold: not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_gddkia_mop.sql, warehouse/models/gold/_gddkia_mop.yml

## GP-201 gold_stage.build_gios_air_quality `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gios_air_quality` holds: Build stage — GIOŚ air quality (register PL-ENV-010). Block air_daily (D): daily mean concentration of PM10, PM2.5, NO2, O3 and SO2 (µg/m³, provisional API values) for Poland and the 16 voivodeships, from silver.gios_air_hourly; a sensor-day counts with at least 18 hourly values; area value = mean of the sensor-day means of its stations. Blocks air_verified_daily (D, Poland) and air_verified_monthly (M, Poland and voivodeships): the verified values of GIOŚ's yearly archive (#3119) from poc_gios_air_verified, own measure_keys, status ok. One frequency per measure_key.
- And these declared checks hold: unique, not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(value)
- And test `gios_air_quality_value_range` passes: GIOŚ air quality (gold.build_gios_air_quality): every daily mean of PM10, PM2.5, NO2, O3 and SO2 lies within 0 to 1,000 µg/m³ for every area. The highest daily means GIOŚ reports for Polish stations are a few hundred µg/m³ (PM10 in winter smog episodes); a value above 1,000 or below 0 is a unit or …

Evidence: warehouse/models/gold_stage/poc_build_gios_air_quality.sql, warehouse/models/gold/_gios_air_quality.yml

## GP-202 gold_stage.build_gios_groundwater `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gios_groundwater` holds: Build stage — GIOŚ groundwater quality monitoring (register PL-ENV-012), block nitrate, annual 2019 on, Poland and voivodeships: monitoring points with nitrate results, points with a sample above 50 mg/l NO3 and their share, per monitoring kind (diagnostic, operational). Licence cc_by_4_0_gios_groundwater.
- And these declared checks hold: not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_gios_groundwater.sql, warehouse/models/gold/_gios_groundwater.yml

## GP-203 gold_stage.build_gios_surface_water `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gios_surface_water` holds: Build stage — GIOŚ surface-water status assessment 2019-2024 (register PL-ENV-011), block status, Poland: surface water bodies by status class per water category (rivers, dam reservoirs, lakes, transitional, coastal, all) and assessment (ecological status and potential, chemical status, overall status; monitoring), counts, class shares and the good-status share; one annual row dated 2024-01-01, period_label 2019-2024. Licence cc_by_4_0_gios_surface_water.
- And these declared checks hold: not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_gios_surface_water.sql, warehouse/models/gold/_gios_surface_water.yml

## GP-204 gold_stage.build_gis_sanitary `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gis_sanitary` holds: Build stage — GIS annual report (register PLS-018), from silver.gis_sanitary_food_samples: food samples examined by the State Sanitary Inspection laboratories and the per cent not meeting health-quality requirements, Poland, all foodstuffs and domestic, annual 2012 onwards, each year from its own report. Values and units as published (samples, per cent); no share is calculated.
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key)

Evidence: warehouse/models/gold_stage/poc_build_gis_sanitary.sql, warehouse/models/gold/_gis_sanitary.yml

## GP-205 gold_stage.build_gleif `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gleif` holds: Build stage — GLEIF LEI counts of the newest golden copy (entity snapshot, daily): by registration status (measure), entity status, legal form (ELF) and entity category (breakdowns, one at a time), per country of legal jurisdiction and, for Poland, voivodeship of the legal address. Silver is latest-only; the totals by registration status keep every snapshot date the table has held (#2797, macros/snapshot_history.sql), the breakdowns the newest only.
- And these declared checks hold: not_null(measure_key), not_null(date_key)

Evidence: warehouse/models/gold_stage/poc_build_gleif.sql, warehouse/models/gold/_gleif.yml

## GP-206 gold_stage.build_gpw_ebi `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gpw_ebi` holds: Build stage — EBI issuer reports published by GPW per month, Poland, total and by category; complete months only (after the month of the oldest report held, before the month of the newest report held: a later report proves the month was read to its end); a month without a report held has no row, never a 0.
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_gpw_ebi.sql, warehouse/models/gold/_gpw_ebi.yml

## GP-207 gold_stage.build_gtfs_gdansk `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gtfs_gdansk` holds: Gold build stage of gtfs_gdansk (PL-ENV-029): scheduled public transport trips per service day of the ZTM Gdańsk GTFS timetable, by GTFS route type (breakdown route_type) and in total (is_total), unit trips, area Gdańsk (TERC:2261011).
- And these declared checks hold: unique, gtfs_value_between, not_null(geography_key), accepted_values(geography_key), not_null(date_key), not_null(observation_status_key), accepted_values(observation_status_key), not_null(raw_sha256)

Evidence: warehouse/models/gold_stage/poc_build_gtfs_gdansk.sql, warehouse/models/gold/_gtfs_gdansk.yml

## GP-208 gold_stage.build_gtfs_krakow `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gtfs_krakow` holds: Gold build stage of gtfs_krakow (PL-ENV-031): scheduled public transport trips per service day of the ZTP Kraków GTFS timetable, by GTFS route type (breakdown route_type) and in total (is_total), unit trips, area Kraków (TERC:1261011).
- And these declared checks hold: unique, gtfs_value_between, not_null(geography_key), accepted_values(geography_key), not_null(date_key), not_null(observation_status_key), accepted_values(observation_status_key), not_null(raw_sha256)

Evidence: warehouse/models/gold_stage/poc_build_gtfs_krakow.sql, warehouse/models/gold/_gtfs_krakow.yml

## GP-209 gold_stage.build_gtfs_poznan `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gtfs_poznan` holds: Gold build stage of gtfs_poznan (PL-ENV-030): scheduled public transport trips per service day of the ZTM Poznań GTFS timetable, by GTFS route type (breakdown route_type) and in total (is_total), unit trips, area Poznań (TERC:3064011).
- And these declared checks hold: unique, gtfs_value_between, not_null(geography_key), accepted_values(geography_key), not_null(date_key), not_null(observation_status_key), accepted_values(observation_status_key), not_null(raw_sha256)

Evidence: warehouse/models/gold_stage/poc_build_gtfs_poznan.sql, warehouse/models/gold/_gtfs_poznan.yml

## GP-210 gold_stage.build_gtfs_wroclaw `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gtfs_wroclaw` holds: Gold build stage of gtfs_wroclaw (PL-ENV-032): scheduled public transport trips per service day of the Wrocław public transport GTFS timetable, by GTFS route type (breakdown route_type) and in total (is_total), unit trips, area Wrocław (TERC:0264011).
- And these declared checks hold: unique, gtfs_value_between, not_null(geography_key), accepted_values(geography_key), not_null(date_key), not_null(observation_status_key), accepted_values(observation_status_key), not_null(raw_sha256)

Evidence: warehouse/models/gold_stage/poc_build_gtfs_wroclaw.sql, warehouse/models/gold/_gtfs_wroclaw.yml

## GP-211 gold_stage.build_gugik_bdot10k `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gugik_bdot10k` holds: Build stage — GUGiK BDOT10k, topographic objects database (register PL-ENV-003): powiat download packages in Poland and in each voivodeship by the year of their current edition (count, '_T' all years, and share in %), at the date the package index was read (entity snapshot, frequency D). Each package counts once in Poland and once in its voivodeship (first 2 TERYT digits).
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_gugik_bdot10k.sql, warehouse/models/gold/_gugik_bdot10k.yml

## GP-212 gold_stage.build_gugik_egib `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gugik_egib` holds: Build stage — GUGiK KI EGiB aggregate WFS register counts (register PL-ENV-006, licence unresolved, internal): parcels and buildings per powiat, voivodeship (sum of its powiats) and Poland (sum of powiats; also the service total and the records outside the powiat list), one date per snapshot = the run date (frequency D). The count is what the county services supplied on the day, not a census.
- And these declared checks hold: not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_gugik_egib.sql, warehouse/models/gold/_gugik_egib.yml

## GP-213 gold_stage.build_gugik_nmt `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gugik_nmt` holds: Build stage — GUGiK elevation sheet indexes: sheet editions (index features) by service (NMT, NMPT, LIDAR x EVRF2007, KRON86; never summed across) and data year, in total and by spatial characteristic as published, and the share of each characteristic (%), for Poland (every feature) and each voivodeship (features whose footprint centroid lies inside its PRG boundary; area code mapped in poc_map_geography), from silver.gugik_nmt_sheets. Rule in the model header. Grain: measure_key x geography_key x breakdown x date_key.
- And these declared checks hold: unique, not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value), not_null(raw_sha256)

Evidence: warehouse/models/gold_stage/poc_build_gugik_nmt.sql, warehouse/models/gold/_gugik_nmt.yml

## GP-214 gold_stage.build_gugik_orto `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gugik_orto` holds: Build stage — GUGiK orthophoto sheet index: sheet editions (index features) by data year, in total and by pixel-size class, and the share of each class (%), for Poland (every feature) and each voivodeship (features whose footprint centroid lies inside its PRG boundary; area code mapped in poc_map_geography), from silver.gugik_orto_sheets. Rule in the model header. Grain: measure_key x geography_key x breakdown x date_key.
- And these declared checks hold: unique, not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value), not_null(raw_sha256)

Evidence: warehouse/models/gold_stage/poc_build_gugik_orto.sql, warehouse/models/gold/_gugik_orto.yml

## GP-215 gold_stage.build_gugik_prng `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gugik_prng` holds: Build stage — GUGiK PRNG, state register of geographical names (register PL-ENV-002): counts of named objects (localities by kind, physiographic objects by category, '_T' all) in Poland and in each voivodeship, powiat and gmina of a published point (main point, or start and end points of a linear object), at the export date of the newest package (entity snapshot, frequency D). Unit named_objects as counted. A linear object whose two ends lie in different units counts once in each.
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_gugik_prng.sql, warehouse/models/gold/_gugik_prng.yml

## GP-216 gold_stage.build_gunb_rwdz `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gunb_rwdz` holds: Build stage — GUNB RWDZ building-permit decisions per month (register PL-ENV-033, block permits): register records by month of decision, Poland, voivodeships (file) and powiats (TERYT code of the record), by kind of investment (single-family house, other, not stated) and in total; months from 2020-01 to the month before the oldest file version. Licence unresolved: internal.
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(value)
- And test `gunb_rwdz_areas` passes: GUNB RWDZ build stage: every month has the total for Poland and all 16 voivodeships, and every month between the first and the last is present. A voivodeship file that stops loading (rejected, not landed) or a month the register leaves empty would otherwise thin the series silently.
- And test `gunb_rwdz_value_range` passes: GUNB RWDZ build stage: every count of building-permit decisions is a whole number between 1 and 100,000 a month. Poland is the largest area: at most 34,105 a month in 2020-01 to 2026-10 (Dev trial 43804193304).

Evidence: warehouse/models/gold_stage/poc_build_gunb_rwdz.sql, warehouse/models/gold/_gunb_rwdz.yml

## GP-217 gold_stage.build_gus_culture `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gus_culture` holds: Build stage — GUS culture observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_gus_culture.sql, warehouse/models/gold/_gold.yml

## GP-218 gold_stage.build_gus_culture_participation `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gus_culture_participation` holds: Build stage — GUS participation in culture observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_gus_culture_participation.sql, warehouse/models/gold/_gold.yml

## GP-219 gold_stage.build_gus_exam_results `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gus_exam_results` holds: Build stage — GUS republication of the CKE/OKE results (register PLS-025, #449), block exam8: mean eighth-grade exam result in % of the maximum number of points, one measure per subject (8), sex as the breakdown (ogółem = total), Poland and the 16 voivodeships, annual 2019-2025, values and units as published (D33); rows with a GUS sign have no value and are not loaded. Licence: GUS terms (gus_copyright_exam_results, source required).
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(value), not_null(raw_sha256)

Evidence: warehouse/models/gold_stage/poc_build_gus_exam_results.sql, warehouse/models/gold/_gus_exam_results.yml

## GP-220 gold_stage.build_gus_health `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gus_health` holds: Build stage — GUS Zdrowie i ochrona zdrowia (register PLS-004, health family; #2451), block health_care_resources: doctors and nurses (31 December; reference years to 2020 as doctors_pre2021 and nurses_pre2021, not comparable with 2021-), general hospitals, their beds and beds per 10,000 population (31 December), inpatients in the year, Poland and the 16 voivodeships, annual, reference years 2012-2024, the edition year of each edition. Values and units as published (D33); rows without a value are not loaded. Licence: GUS terms (gus_copyright_health, source required).
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(value), not_null(raw_sha256)

Evidence: warehouse/models/gold_stage/poc_build_gus_health.sql, warehouse/models/gold/_gus_health.yml

## GP-221 gold_stage.build_gus_nsp2021 `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gus_nsp2021` holds: Build stage — GUS NSP 2021 census final results (register PLS-005): block census_2021 (population 2011 and 2021, urban and rural population, urban share, census activity, employment and unemployment rates) and block housing_2021 (inhabited dwellings, rooms, useful floor area, population in dwellings, rooms and persons per dwelling, persons per room, floor area per dwelling and per person, censuses 2011 and 2021; #2921). Poland and the 16 voivodeships, annual (census year), reference date 31 March; values and units as published.
- And these declared checks hold: not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_gus_nsp2021.sql, warehouse/models/gold/_gus_nsp2021.yml

## GP-222 gold_stage.build_gus_psr2020 `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gus_psr2020` holds: Build stage — GUS PSR 2020 agricultural census (register PLS-006): block agricultural_census_2020 (part 2 of "Charakterystyka gospodarstw rolnych w 2020 r.": holdings 2010 and 2020, agricultural land, average agricultural land per holding, cattle, pigs by voivodeship; part 1 TABL. 1: holdings and agricultural land of Poland by area group, 2010 and 2020) and block agricultural_census_report (the voivodeship tables of the "Raport z wyników" annex, 2010 and 2020: holdings by type of activity and area group, average area, land use, sown area, livestock and livestock density, fertilisers, machines per 100 holdings, households by source of income; #2922). Poland and the 16 voivodeships, annual (census year); values and units as published (the annex in thousands where it says so); the breakdown printed across the columns or rows in breakdown_json.
- And these declared checks hold: not_null(block_id), not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_gus_psr2020.sql, warehouse/models/gold/_gus_psr2020.yml

## GP-223 gold_stage.build_gus_strateg `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gus_strateg` holds: Build stage — GUS STRATEG (register PLS-003), block sor: the observed annual values of the indicators of the Strategy for Responsible Development for the EU countries and aggregates (EU-27 2020, EU-27 2007) and the voivodeships, one measure per SOR indicator dimension. Values and units as published; targets are not loaded; licence cc_by_4_0_gus_strateg.
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_gus_strateg.sql, warehouse/models/gold/_gus_strateg.yml

## GP-224 gold_stage.build_gus_teryt `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gus_teryt` holds: Build stage — GUS TERYT, national official register of the territorial division (register PLS-007): counts of register records at the catalogue state date (entity snapshot, frequency D). Block terc: TERC records below an area (Poland, each voivodeship, each powiat) by unit type as published; block simc: SIMC (official variant) localities and their parts in Poland and in each voivodeship, powiat and gmina, by RM locality type code as published; '_T' all types. Units territorial_units and localities as counted. The TERC units themselves are the Polish areas of dim_geography.
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_gus_teryt.sql, warehouse/models/gold/_gus_teryt.yml

## GP-225 gold_stage.build_gus_tourism `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_gus_tourism` holds: Build stage — GUS tourism observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_gus_tourism.sql, warehouse/models/gold/_gold.yml

## GP-226 gold_stage.build_icp `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_icp` holds: Build stage — World Bank ICP observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_icp.sql, warehouse/models/gold/_gold.yml

## GP-227 gold_stage.build_ids `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_ids` holds: Build stage — World Bank IDS external debt stocks (US$, % of GNI) and debt service (US$, % of GNI, % of exports), debtor economy × counterpart WLD, annual, actual years only (no projections); about 120 low- and middle-income economies and their World Bank groups, no Poland or EU member state.
- And these declared checks hold: not_null(measure_key), not_null(date_key)

Evidence: warehouse/models/gold_stage/poc_build_ids.sql, warehouse/models/gold/_world_bank_ids.yml

## GP-228 gold_stage.build_ilostat `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_ilostat` holds: Build stage — ILOSTAT national (reported) labour force series for the EU27 members: unemployment rate (annual and quarterly, separate measures), employment-to-population ratio, labour force participation rate (age bands 15+, 15-24, 25+, 15-64 as measures) and the youth NEET rate, by sex. Per cent, as published.
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(sex_code), accepted_values(sex_code)

Evidence: warehouse/models/gold_stage/poc_build_ilostat.sql, warehouse/models/gold/_ilostat.yml

## GP-229 gold_stage.build_imgw_api `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_imgw_api` holds: Build stage — IMGW public data API: Poland daily mean air temperature from the provisional synoptic snapshots (station day = mean of the 8 main synoptic terms, all eight required; Poland = mean of at least 30 stations), status provisional, its own series next to the verified archive (O31). Rule in the model header.
- And these declared checks hold: unique, not_null(measure_key), not_null(date_key), not_null(value), accepted_values(observation_status_key)

Evidence: warehouse/models/gold_stage/poc_build_imgw_api.sql, warehouse/models/gold/_imgw_api.yml

## GP-230 gold_stage.build_imgw_archive `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_imgw_archive` holds: Build stage — IMGW observation archive (daily synoptic station files): Poland daily mean air temperature (mean of the station daily means, D, Poland only, at least 30 stations) and monthly mean air temperature and monthly precipitation total (mean over the stations with a complete month, M), from silver.imgw_archive_synop_daily, for Poland (at least 30 stations) and each voivodeship (stations whose coordinates lie inside its PRG boundary, at least one; area code mapped in poc_map_geography). Rule in the model header. Grain: measure_key x geography_key x date_key.
- And these declared checks hold: unique, not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value), not_null(raw_sha256)

Evidence: warehouse/models/gold_stage/poc_build_imgw_archive.sql, warehouse/models/gold/_imgw_archive.yml

## GP-231 gold_stage.build_internet_gov_broadband `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_internet_gov_broadband` holds: Build stage — internet.gov.pl fixed broadband coverage of address points (register PL-ENV-034), quarterly, from silver.internet_gov_broadband_coverage: address points within coverage and all address points for Poland and the 16 voivodeships; for Poland also within at least 100 Mb/s and at least 1 Gb/s (sums of the printed bandwidth classes) and by kind of coverage (actual, wholesale only, theoretical only, none) with the printed share of all address points as separate measures. No share is calculated. Values and units as published (address points, per cent).
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key)

Evidence: warehouse/models/gold_stage/poc_build_internet_gov_broadband.sql, warehouse/models/gold/_internet_gov_broadband.yml

## GP-232 gold_stage.build_irena_stat `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_irena_stat` holds: Build stage — IRENASTAT (register GL-035), block elecstat: installed electrical capacity (MW, stock) and electricity generation (GWh, flow) by country, one measure per data type and technology (26 technologies, parents and children side by side, never summed), grid connection as the breakdown (All = total), annual, values as published; licence unresolved (internal).
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_irena_stat.sql, warehouse/models/gold/_irena_stat.yml

## GP-233 gold_stage.build_itu_datahub `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_itu_datahub` holds: Build stage — ITU DataHub (register GL-031) via World Bank Data360 ITU_DH, block itu_dh: the numeric ICT indicators by economy, one measure per indicator and published unit (counts, per 100 inhabitants, % of population or households, bandwidth, traffic, prices in USD, PPP and % of GNI per person), annual, values as published; sex, age, urbanisation and skill level as breakdowns, total only where the source gives '_T' or no breakdown; text indicators (IT_COMP_*) not loaded; licence unresolved (internal).
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_itu_datahub.sql, warehouse/models/gold/_itu_datahub.yml

## GP-234 gold_stage.build_kgpsp_interventions `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_kgpsp_interventions` holds: Build stage — KG PSP standard summary tables, annual 2016 on, Poland and the 16 voivodeships: block incidents (table 1, incidents by type and size) and block casualties (table 10, deaths and injured in fires and local hazards by group, counts only). From 2023 voivodeships and Poland are sums of the published gmina rows.
- And these declared checks hold: not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_kgpsp_interventions.sql, warehouse/models/gold/_kgpsp_interventions.yml

## GP-235 gold_stage.build_knf_banking `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_knf_banking` holds: Build stage — KNF monthly banking-sector data (register PLG-017): seven measures of block banking_sector (total assets, net profit year to date, gross non-financial receivables without and with impairment, non-financial deposits, employees: monthly; total capital ratio: quarterly), Poland, the whole sector as total and the bank groups (commercial banks, branches of credit institutions, cooperative banks) as breakdown bank_group; values as published (zł, persons, a fraction for the ratio).
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key)
- And test `knf_banking_selected_items` passes: knf_banking: each of the seven items the Gold build stage picks by sheet and item path has rows for the whole banking sector ('Sektor bankowy', is_total). A label that KNF renames would otherwise drop a measure silently; returns the number of items found when it is not seven.

Evidence: warehouse/models/gold_stage/poc_build_knf_banking.sql, warehouse/models/gold/_knf_banking.yml

## GP-236 gold_stage.build_knf_entities `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_knf_entities` holds: Build stage - Polish entries of the ESMA registers, Poland: by status with entity type and office type as breakdowns at the download day (register_entries, D, latest-only), and entries by year of authorisation (authorisations, A) and of withdrawal (withdrawals, A), in total and by entity type. Only periods with an entry have a row; the year of the download day is provisional.
- And these declared checks hold: unique, not_null(measure_key), not_null(frequency), accepted_values(frequency), not_null(date_key), not_null(geography_key), accepted_values(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_knf_entities.sql, warehouse/models/gold/_knf_entities.yml

## GP-237 gold_stage.build_knf_espi `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_knf_espi` holds: Build stage — ESPI issuer reports received by KNF (OAM list) per month, Poland, total and by ESPI form code; complete months only (after the month of the oldest day held, before the month of the newest day held: a later report proves the month was read to its end).
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_knf_espi.sql, warehouse/models/gold/_knf_espi.yml

## GP-238 gold_stage.build_knf_pensions `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_knf_pensions` holds: Build stage — KNF quarterly PPK information (register PLG-018): net asset value of the PPK target-date funds, one measure knf_pensions:ppk_net_assets:thousand_pln, frequency Q from 2020 Q1, Poland; the total and each managing institution (breakdown manager); values as published (thousand PLN).
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key)

Evidence: warehouse/models/gold_stage/poc_build_knf_pensions.sql, warehouse/models/gold/_knf_pensions.yml

## GP-239 gold_stage.build_knf_warnings `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_knf_warnings` holds: Build stage - entries on the KNF public warning list per copy of the list (frequency D at the download date, Poland): in total, by legal basis, by level of the prosecutor's office, by kind of identifier, and those mentioning a final ruling. One measure_key per breakdown; a date has rows only when the list changed.
- And these declared checks hold: unique, not_null(measure_key), not_null(frequency), accepted_values(frequency), not_null(date_key), not_null(geography_key), accepted_values(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_knf_warnings.sql, warehouse/models/gold/_knf_warnings.yml

## GP-240 gold_stage.build_kowr_markets `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_kowr_markets` holds: Build stage — KOWR weekly grain report (register PLS-033): FOB export prices in EUR/t of milling wheat, feed barley and maize by export market (US Gulf, Rouen, Bordeaux, Black Sea ports), daily at the quotation date the report names (one quotation a week), values and unit as published (stated source KE, EBC, NBP). Black Sea ports stay '_X'. The weekly tables of the report stay in Silver.
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), accepted_values(geography_key), not_null(frequency), accepted_values(frequency), not_null(value)
- And test `kowr_markets_value_range` passes: KOWR FOB export prices (gold.build_kowr_markets): every price lies between 50 and 1000 EUR/t. The 1,090 quotations of March 2023 to November 2026 range from 154 to 358 EUR/t (HRW US Gulf, 29.03.2023; Dev trial 45920665418); the bounds catch a zł/t value or a change in % read as the price, not small …

Evidence: warehouse/models/gold_stage/poc_build_kowr_markets.sql, warehouse/models/gold/_kowr_markets.yml

## GP-241 gold_stage.build_kprm_work_list `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_kprm_work_list` holds: Build stage - government drafts published on the work list of the Council of Ministers, Poland, per month (measures ...:monthly, M) and per year (...:annual, A): in total, by kind of document, by current status and by responsible body (one measure_key per breakdown and frequency). Only periods with a published draft have a row (no zero filling); the period of the download date is provisional; planned adoption dates are not counted.
- And these declared checks hold: unique, not_null(measure_key), not_null(frequency), accepted_values(frequency), not_null(date_key), not_null(geography_key), accepted_values(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_kprm_work_list.sql, warehouse/models/gold/_kprm_work_list.yml

## GP-242 gold_stage.build_lasy_bdl `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_lasy_bdl` holds: Build stage — Lasy Państwowe Bank Danych o Lasach snapshot of the forest districts (register PL-ENV-018): count of forest districts and the planar area of their territorial ranges in m² (EPSG:2180, computed from the WFS geometry), Poland and the 16 voivodeships (point on the district's surface in a PRG gmina) and per regional directorate (RDLP) under Poland, plus the area of each district; one date = the download date (frequency D).
- And these declared checks hold: not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_lasy_bdl.sql, warehouse/models/gold/_lasy_bdl.yml

## GP-243 gold_stage.build_mf_biala_lista `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_mf_biala_lista` holds: Build stage — MF VAT white list flat file entries (taxpayer × account hashes) by taxpayer status and virtual-account masks, Poland. Silver holds the newest file only; every series keeps each file date the table has held (#2797, macros/snapshot_history.sql). Licence unresolved: internal.
- And these declared checks hold: not_null(measure_key), not_null(date_key)

Evidence: warehouse/models/gold_stage/poc_build_mf_biala_lista.sql, warehouse/models/gold/_mf_biala_lista.yml

## GP-244 gold_stage.build_mf_jst_budgets `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_mf_jst_budgets` holds: Build stage — MF local government budgets observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_mf_jst_budgets.sql, warehouse/models/gold/_gold.yml

## GP-245 gold_stage.build_mrirw_zsrir `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_mrirw_zsrir` holds: Build stage — MRiRW ZSRIR market bulletins (register PLS-032): monthly average purchase prices of cereals (by grain and use), raw cow's milk and pigs for slaughter (live weight), Poland, as published in the newest issue of each bulletin. Unit and currency as published (D33); cells without a price are not loaded.
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_mrirw_zsrir.sql, warehouse/models/gold/_mrirw_zsrir.yml

## GP-246 gold_stage.build_mrpips_social_assistance `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_mrpips_social_assistance` holds: Build stage — MRPiPS social assistance observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_mrpips_social_assistance.sql, warehouse/models/gold/_gold.yml

## GP-247 gold_stage.build_mrpips_unemployment `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_mrpips_unemployment` holds: Build stage — MRPiPS registered unemployment observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_mrpips_unemployment.sql, warehouse/models/gold/_gold.yml

## GP-248 gold_stage.build_ms_isws `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_ms_isws` holds: Build stage — Ministry of Justice ISWS multi-year workbooks (register PLG-031), Poland, annual: common courts' cases received, resolved and pending (total and six case types), average duration of court proceedings in months (total, regional and district courts), adoption cases and notarial acts. Values and units as published (cases, months, notarial acts).
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), accepted_values(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_ms_isws.sql, warehouse/models/gold/_ms_isws.yml

## GP-249 gold_stage.build_ms_krs `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_ms_krs` holds: Gold build stage of the Open KRS API: entities loaded with a current extract, by legal form and seat voivodeship. Measure ms_krs:lei_selection:entities (daily, one date: the day of the newest request) and ms_krs:lei_selection:registered (monthly, by the month of registration in KRS; a month without registrations has no row). Counts of what is loaded from the selection (entities with an LEI), not of Polish companies or of all registrations.
- And these declared checks hold: not_null(measure_key), not_null(geography_key), not_null(value), not_null(date_key), accepted_values(frequency)

Evidence: warehouse/models/gold_stage/poc_build_ms_krs.sql, warehouse/models/gold/_ms_krs.yml

## GP-250 gold_stage.build_mz_health_bulletin `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_mz_health_bulletin` holds: Build stage — MZ / Centrum e-Zdrowia Biuletyn Statystyczny (register PLS-017, #2957), block health_bulletin: health workers licensed and employed (persons and per 10,000 population, 31 December), general hospitals and beds, general hospital activity (inpatient cases, patient-days in thousands, average stay, bed use), Poland and the 16 voivodeships, annual, reference years 2018-2024, latest edition per reference year. Values and units as published (D33). Licence unresolved: internal only (the publish gate keeps it out of v1 and v2).
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(value), not_null(raw_sha256)
- And test `mz_health_bulletin_value_range` passes: MZ statistical bulletin (gold.build_mz_health_bulletin): every value lies within a plausible range for its unit and statistic, for Poland and the voivodeships. The bounds catch a column taken from the wrong header, a rank read as a value or a unit error (e.g.

Evidence: warehouse/models/gold_stage/poc_build_mz_health_bulletin.sql, warehouse/models/gold/_mz_health_bulletin.yml

## GP-251 gold_stage.build_nbp `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_nbp` holds: Build stage — NBP exchange rates and gold fixings observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_nbp.sql, warehouse/models/gold/_gold.yml

## GP-252 gold_stage.build_nbp_banking `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_nbp_banking` holds: Build stage — NBP capital adequacy of the banking sector (PLG-038, COREP), senior loan officer opinion survey (PLG-044) and banking sector financial data (PLG-037). Block capital_adequacy: own funds, capital tiers, risk exposure amounts and the total capital, CET1 and Tier 1 ratios of the banking sector, quarterly from 2014Q1, one measure per sheet x item. Block credit_survey: net percentages and diffusion indices of the banks' answers on credit standards, terms, their factors and loan demand, quarterly from 2003Q4, one measure per statistic x question x item.
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(frequency), accepted_values(frequency), not_null(value), not_null(observation_status_key), accepted_values(observation_status_key)

Evidence: warehouse/models/gold_stage/poc_build_nbp_banking.sql, warehouse/models/gold/_nbp_banking.yml

## GP-253 gold_stage.build_nbp_bop `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_nbp_bop` holds: Build stage — NBP balance of payments observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_nbp_bop.sql, warehouse/models/gold/_gold.yml

## GP-254 gold_stage.build_nbp_financial `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_nbp_financial` holds: Build stage — NBP financial accounts (PLG-039) and investment funds statistics (PLG-040). Block financial_accounts: every series of the quarterly accounts (stocks from Q4 2003, transactions from 2004, by sector), the quarterly from-whom-to-whom stocks (from Q4 2012, by debtor and creditor) and the annual accounts (consolidated and non-consolidated, from 2003), one measure per file x consolidation x data type x item x instrument x sector (or debtor x creditor), million PLN. Block investment_funds: every item of Tab.1 to Tab.6 of the funds workbook, quarterly from Q2 2010, million PLN or a number of entities (Tab.1). Poland; values as published (never rescaled; nested items never summed; NBP's zeros kept; confidential and unavailable cells are no rows).
- And these declared checks hold: not_null(measure_key), not_null(measure_name), not_null(date_key), not_null(geography_key), not_null(frequency), accepted_values(frequency), not_null(value), not_null(observation_status_key), accepted_values(observation_status_key)

Evidence: warehouse/models/gold_stage/poc_build_nbp_financial.sql, warehouse/models/gold/_nbp_financial.yml

## GP-255 gold_stage.build_nbp_interest_rates `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_nbp_interest_rates` holds: Build stage — NBP interest rates observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_nbp_interest_rates.sql, warehouse/models/gold/_gold.yml

## GP-256 gold_stage.build_nbp_markets `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_nbp_markets` holds: Build stage — NBP yields on Treasury securities at primary auctions (PLG-043): the yield at the stop price of each Treasury bill tenor and bond line, dated by the auction, from every copy of NBP's current table kept since 1 Dec 2026; one measure per line. Poland; per cent as published.
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(frequency), accepted_values(frequency), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_nbp_markets.sql, warehouse/models/gold/_nbp_markets.yml

## GP-257 gold_stage.build_nbp_monetary `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_nbp_monetary` holds: Build stage — NBP monetary statistics (PLG-004) and MFI balance-sheet statistics (PLG-005): nine measures of block monetary, Poland, monthly from December 1996 (M3 growth from 2005): M3, M2, M1 and currency in circulation (stocks), M3 annual growth rate (transaction-based, per cent), MFI loans to households and to non-financial corporations, MFI deposits of households and of non-financial corporations (stocks); values as published (PLN million, per cent).
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_nbp_monetary.sql, warehouse/models/gold/_nbp_monetary.yml

## GP-258 gold_stage.build_nbp_monetary_policy `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_nbp_monetary_policy` holds: Build stage — NBP central bank interest rates by month (PLG-042): refinancing, rediscount, lombard, deposit, discount and reference rates, reserve requirement ratios and the interest rate on required reserves, the rate in force at the end of each month from 2022-01, one measure per item. Poland; per cent per annum as published.
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(frequency), accepted_values(frequency), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_nbp_monetary_policy.sql, warehouse/models/gold/_nbp_monetary_policy.yml

## GP-259 gold_stage.build_nbp_payments `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_nbp_payments` holds: Build stage — NBP banknotes and coins in circulation (PLG-041) and payment cards, card transactions, ATMs and acquiring (PLG-045). Block cash: circulation by denomination at the end of the month (million pieces, million zł) from January 2007, lodgements at and withdrawals from NBP per quarter from 2007Q1, frequency rates of return from 2007Q4. Block cards: cards in issue by type (quarterly from 1998Q4), number and value of card transactions (quarterly from 1999Q1, annual from 1998), ATMs and CDMs with their transactions (from 2004Q4) and card acquiring (from 2015Q2), quarterly and annual sheets as separate measures. Poland; values as published.
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(frequency), accepted_values(frequency), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_nbp_payments.sql, warehouse/models/gold/_nbp_payments.yml

## GP-260 gold_stage.build_nbp_prices `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_nbp_prices` holds: Build stage — NBP core inflation indices (PLG-035) and inflation expectations of enterprises (PLG-036). Block core_inflation: the CPI and the four core measures as indices (same period of the previous year = 100, and previous period = 100), monthly from January 2001, quarterly from 2001Q1 and annual from 2001, one measure per index x base x frequency. Block inflation_expectations: the per cent of firms per answer and the balance statistic, quarterly from 2008Q3. Poland; values as published.
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(frequency), accepted_values(frequency), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_nbp_prices.sql, warehouse/models/gold/_nbp_prices.yml

## GP-261 gold_stage.build_nbp_reserves `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_nbp_reserves` holds: Build stage — NBP official reserve assets (PLG-046) and the template on international reserves and foreign currency liquidity (PLG-047). Block reserve_assets: official reserve assets and their components (monetary gold, SDRs, reserve position in the IMF, other reserve assets) at month ends from January 1998, and official reserve assets at year ends from December 1993, one measure per component x frequency x currency (PLN, EUR, USD). Block reserves_liquidity: every line of the IMF SDDS template by residual maturity, monthly from January 2017, one measure per line x maturity x currency; the gold volume (million fine troy ounces) once. Poland; values as published (never converted; nested lines never summed; NBP's zeros kept).
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(frequency), accepted_values(frequency), not_null(value), not_null(observation_status_key), accepted_values(observation_status_key)

Evidence: warehouse/models/gold_stage/poc_build_nbp_reserves.sql, warehouse/models/gold/_nbp_reserves.yml

## GP-262 gold_stage.build_nfz_contracts `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_nfz_contracts` holds: Build stage — NFZ contracts API (register PLS-014): zohelo's counts and sums over the published agreement register (silver.nfz_contracts_agreements), annual by contract year, for the 16 NFZ regional branches (= voivodeships) and Poland (sum over the branches): agreements, healthcare providers (NFZ provider codes) and the contracted amount in PLN (sum of published amounts; agreements without an amount are not in it), totals over the NFZ service types only (the breakdown by service type is left to the per-block Gold load, D35). Contract amounts are ceilings for the year, not expenditure.
- And these declared checks hold: unique, not_null(measure_key), not_null(date_key), not_null(geography_key), accepted_values(geography_key), not_null(value)
- And test `nfz_contracts_value_range` passes: NFZ contracts (gold.build_nfz_contracts): every value lies within a plausible range for its unit, for Poland and the NFZ branches (totals over the service types), and Poland's total contracted amount of every contract year but the newest (a year NFZ has just opened can still be small) is at least …

Evidence: warehouse/models/gold_stage/poc_build_nfz_contracts.sql, warehouse/models/gold/_nfz_contracts.yml

## GP-263 gold_stage.build_nfz_pharmacy_refunds `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_nfz_pharmacy_refunds` holds: Gold build stage of NFZ pharmacy refunds (NFZ statistics API /monthly-provisions, register PLS-013, #2930): monthly observations, Poland (PL) and the 16 voivodeships (TERC:02 ... TERC:32), each for all reimbursed medicines (breakdown {}, is_total) and for each of the 14 ATC main groups (breakdown {"atc": "<code>"}, the group name as label). The groups do not sum to the total: medicines outside the 14 groups (the API's group "-") are only in the total; no remainder is derived.
- And these declared checks hold: unique, not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value), not_null(raw_sha256)

Evidence: warehouse/models/gold_stage/poc_build_nfz_pharmacy_refunds.sql, warehouse/models/gold/_nfz_pharmacy_refunds.yml

## GP-264 gold_stage.build_nfz_services `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_nfz_services` holds: Gold build stage of the NFZ statistics API, services (register PLS-012), from silver.nfz_services_basic_data, whole-year tables 2009-2024 (frequency A). One block per catalog (1a, 1b, 1c, 1d, 1w). Each benefit is its own measure: measure_key nfz_services:<catalog>:<unit code>:<NFZ product code>:<measure>, breakdown {} (the API publishes no total over benefits). Hospitalisations and patients of every loaded benefit for Poland; every published measure (patients, hospitalisations, hospitalisations per patient, the two percentages, median and mode length of stay, average values in PLN and NFZ points) for Poland and the 16 NFZ regional branches (voivodeships, TERC keys) of the JGP groups in poc_nfz_services_detail() (the KPI groups N01, H13, H15, A48). Values and units as published (D33); nulls are not loaded.
- And these declared checks hold: not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value), not_null(raw_sha256)
- And test `nfz_services_gold_benefits` passes: NFZ services: (1) every benefit with a published Polish whole-year number of hospitalisations in silver.nfz_services_basic_data has that series in gold.build_nfz_services, and (2) every JGP group of poc_nfz_services_detail() (the KPI groups) is loaded in Silver, so a product code that NFZ retires …

Evidence: warehouse/models/gold_stage/poc_build_nfz_services.sql, warehouse/models/gold/_nfz_services.yml

## GP-265 gold_stage.build_nfz_waiting_times `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_nfz_waiting_times` holds: Build stage — NFZ waiting times (API Terminy Leczenia v1.4, register PLS-015), block waiting_lists: monthly counts by voivodeship and Poland, per case (stable, urgent): waiting lists listed in the snapshot month, persons awaiting at the end of the statistics month summed over the lists that published a count, each list once (zohelo calculation), and the number of those lists. Values as counted from unchanged published values; licence nfz_itl_api_terms.
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), accepted_values(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_nfz_waiting_times.sql, warehouse/models/gold/_nfz_waiting_times.yml

## GP-266 gold_stage.build_nid_monuments `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_nid_monuments` holds: Gold build stage of nid_monuments: objects and register entries of the NID register of immovable monuments by powiat, voivodeship and Poland, on the date the lists state (frequency D, one snapshot).

Evidence: warehouse/models/gold_stage/poc_build_nid_monuments.sql, warehouse/models/gold/_nid_monuments.yml

## GP-267 gold_stage.build_oecd `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_oecd` holds: Build stage — OECD business confidence (BCICP), consumer confidence (CCICP) and the composite leading indicator (LI), amplitude adjusted, long-term average = 100, monthly, from silver.oecd_cli; areas through map_geography (ISO 3166 alpha-3 countries, EU27_2020 as the Eurostat aggregate, other OECD aggregates).
- And these declared checks hold: not_null(measure_key), not_null(date_key)

Evidence: warehouse/models/gold_stage/poc_build_oecd.sql, warehouse/models/gold/_oecd.yml

## GP-268 gold_stage.build_openalex `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_openalex` holds: Gold build stage of OpenAlex (CD-028): annual works with an author affiliated with an institution in Poland, all, open access and by OpenAlex field (block works_pl), and works and open-access works per Polish institution for the recent years OpenAlex lists (block institutions_pl); values and units as published, the current year provisional. Grain: measure_key × breakdown × date_key.
- And these declared checks hold: unique, not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_openalex.sql, warehouse/models/gold/_openalex.yml

## GP-269 gold_stage.build_opendata_org `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_opendata_org` holds: Build stage — OpenData.org (BrightQuery) counts of the newest Senzing snapshot (entity snapshot, daily): organizations, business contacts and locations (one measure each) per country of the address, broken down by state (organizations, locations) or role (business contacts), one breakdown at a time with its total. Counts only: no names, addresses or person fields.
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_opendata_org.sql, warehouse/models/gold/_opendata_org.yml

## GP-270 gold_stage.build_osm_poland `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_osm_poland` holds: Build stage - OpenStreetMap objects per voivodeship at the extract date of each release (frequency D), one block per counted tag key, one measure per key x kind (node, way, relation), breakdown by value as tagged plus the key's total. Voivodeships only (the extracts overlap at the borders). © OpenStreetMap contributors, ODbL 1.0 (share-alike): published OSM-based series carry ODbL.
- And these declared checks hold: unique, not_null(measure_key), not_null(frequency), accepted_values(frequency), not_null(date_key), not_null(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_osm_poland.sql, warehouse/models/gold/_osm_poland.yml

## GP-271 gold_stage.build_otomoto `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_otomoto` holds: Build stage — OTOMOTO Insights (register CD-034), block insights: Poland, monthly from January 2025, average daily active listings on OTOMOTO and the traffic indices (monthly users and buyers, January 2025 = 100), by segment of the report (breakdown_json segment). Values and units as published; licence unresolved, so internal.
- And these declared checks hold: not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_otomoto.sql, warehouse/models/gold/_otomoto.yml

## GP-272 gold_stage.build_owid `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_owid` holds: Build stage — Our World in Data (register CD-031), three charts of third-party data, annual, one block and measure per chart: consumption-based CO2 emissions per capita (Global Carbon Budget, tonnes per person), electoral democracy index (V-Dem, 0 to 1), GDP per capita (Maddison Project Database, international-$ in 2011 prices); every country by ISO alpha-3, World (WB:WLD) and Kosovo, from 1900 (the calendar); an exact 0 of the CO2 chart is a missing value and is not built. Licence unresolved (the producers' own terms are not read), so no row reaches a published file.
- And these declared checks hold: not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_owid.sql, warehouse/models/gold/_owid.yml

## GP-273 gold_stage.build_pig_boreholes `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_pig_boreholes` holds: Build stage — PIG-PIB CBDG boreholes snapshot counts (register PL-ENV-014): boreholes in the register, total and by drilling purpose (Cel wiercenia as published, '_U' where none), Poland, the 16 voivodeships and the powiats (borehole point in a PRG gmina boundary, codes from the gmina's TERYT code), one date = the download date (frequency D): the register state on that date. Borehole names are not in Gold.
- And these declared checks hold: not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_pig_boreholes.sql, warehouse/models/gold/_pig_boreholes.yml

## GP-274 gold_stage.build_pig_midas `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_pig_midas` holds: Build stage — PIG-PIB MIDAS snapshot counts (register PL-ENV-015): documented mineral deposits (distinct deposit numbers, total and by mineral, Kopalina) and current mining areas (contours and legal area in m2), Poland and the 16 voivodeships (point on the contour's surface in the PRG voivodeship boundary), one date = the download date of the layer (frequency D).
- And these declared checks hold: not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_pig_midas.sql, warehouse/models/gold/_pig_midas.yml

## GP-275 gold_stage.build_pkw `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_pkw` holds: Build stage - PKW election results (register PLG-029): blocks sejm, pe, sejmik, prezydent; frequency D at the election day. Poland and voivodeships: turnout, eligible voters, ballots issued, valid votes, votes per list or candidate and list shares as published; powiats and gminas: turnout as published (Sejm, EP, sejmiki) and eligible voters and ballots issued (President). Abroad and ships rows are left out here; every published value, votes per list or candidate by powiat and gmina included, is in the per-block tables gold.pkw_observations (gold.observations, #3502).
- And these declared checks hold: not_null(measure_key), not_null(block_id), accepted_values(block_id), not_null(frequency), accepted_values(frequency), not_null(date_key), accepted_values(date_key), not_null(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_pkw.sql, warehouse/models/gold/_pkw.yml

## GP-276 gold_stage.build_policja_statistics `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_policja_statistics` holds: Build stage — Polish Police statistics portal (register PLG-033): offences recorded, offences detected and the detection rate (%), all offences and seven selected categories, Poland and the 16 voivodeships, annual from 1999. Values and units as published; cells without a value are not loaded.
- And these declared checks hold: not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_policja_statistics.sql, warehouse/models/gold/_policja_statistics.yml

## GP-277 gold_stage.build_prg `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_prg` holds: Build stage of GUGiK PRG. Block jednostki_administracyjne: area of every Polish administrative unit with a PRG boundary as PRG publishes it (JPT_POWIER, hectares; D33: stored as published, KPI area converts to km²), daily at the PRG edition held. Block punkty_adresowe (#3106): number of address points of the newest national address package per gmina, powiat, voivodeship and Poland, daily at the package's Last-Modified date.
- And these declared checks hold: not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value)
- And test `gugik_prg_address_points_value_range` passes: GUGiK PRG build stage, block punkty_adresowe (#3106): every count of address points is a whole number between 1 and 10,000,000 (Poland, the largest area: 8,647,096 points in the package of 26 Nov 2026, Dev trial 45827301180).

Evidence: warehouse/models/gold_stage/poc_build_prg.sql, warehouse/models/gold/_gugik_prg.yml

## GP-278 gold_stage.build_pse_reports `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_pse_reports` holds: Build stage — PSE Reports API v2 (register PL-ENV-019): daily observations for Poland, frequency D only. Block rce_pln: market energy price RCE, daily mean of the 15-minute values (PLN/MWh as published). Block his_wlk_cal: power demand, wind and photovoltaic generation, daily means of the 15-minute values (MW as published). Only days complete for the measure (every period of the local day with a value); incomplete days are left out, never partially averaged.
- And these declared checks hold: unique, not_null(measure_key), accepted_values(measure_key), not_null(date_key), not_null(geography_key), accepted_values(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_pse_reports.sql, warehouse/models/gold/_pse_reports.yml

## GP-279 gold_stage.build_public_finance `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_public_finance` holds: Build stage — Public finance (budget execution, public and Treasury debt, KRUS benefits) observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_public_finance.sql, warehouse/models/gold/_gold.yml

## GP-280 gold_stage.build_pzh_epimeld `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_pzh_epimeld` holds: Build stage — NIZP PZH-PIB EPIMELD annual bulletins (register PLS-019): registered cases and incidence per 100,000 population per disease (ICD-10 codes of the table title, part of the measure), per year, for Poland and the voivodeships. Values and units as published; values of a bulletin marked "wstępne" are provisional.
- And these declared checks hold: unique, not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_pzh_epimeld.sql, warehouse/models/gold/_pzh_epimeld.yml

## GP-281 gold_stage.build_radon `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_radon` holds: Gold build stage of RAD-on / POL-on: operating institutions by kind and study programmes in operation by level, Poland and voivodeships, on the day of the newest download (frequency D; no history yet). A count of the register's records as RAD-on serves them.
- And these declared checks hold: not_null(measure_key), not_null(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_radon.sql, warehouse/models/gold/_radon.yml

## GP-282 gold_stage.build_rpwdl `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_rpwdl` holds: Build stage — RPWDL register counts (register PLS-020): active healthcare providers, establishments, organisational units, beds in organisational cells and professional practices (also by practice register), Poland and the 16 voivodeships, one state per snapshot year (annual, date_key = 1 January of the snapshot year; the current year moves with each weekly load, a past year keeps its last load, #3139).
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_rpwdl.sql, warehouse/models/gold/_rpwdl.yml

## GP-283 gold_stage.build_rspo `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_rspo` holds: Build stage — RSPO register counts (register PLS-021): entries of the register of schools and educational institutions, total and by institution type, public status and governing-body class (one breakdown at a time), Poland, voivodeships, powiats and gminas, state of 30 September 2020-2025 (annual, date_key = 1 January of the reference year).
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_rspo.sql, warehouse/models/gold/_rspo.yml

## GP-284 gold_stage.build_sdds_calendar `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_sdds_calendar` holds: Build stage - expected releases of NBP and Ministry of Finance statistics in the SDDS advance release calendar per month of the release date (frequency M, Poland): in total and by publisher. One measure_key per breakdown; only rows with check_status 'ok'; a month without a release has no row; 'provisional' for months not yet over when the workbook was downloaded.
- And these declared checks hold: unique, not_null(measure_key), not_null(frequency), accepted_values(frequency), not_null(date_key), not_null(geography_key), accepted_values(geography_key), not_null(observation_status_key), accepted_values(observation_status_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_sdds_calendar.sql, warehouse/models/gold/_sdds_calendar.yml

## GP-285 gold_stage.build_sejm `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_sejm` holds: Build stage - Sejm of the Republic of Poland, terms 9 and 10 (from November 2019), Poland: distinct held sitting days (block sitting_days), votings (block votings) and prints by delivery date (block prints) per month (M). Only months in which something happened have a row (no zero filling); the month of the build date is provisional.
- And these declared checks hold: not_null(measure_key), accepted_values(measure_key), not_null(frequency), accepted_values(frequency), not_null(date_key), not_null(geography_key), accepted_values(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_sejm.sql, warehouse/models/gold/_sejm.yml

## GP-286 gold_stage.build_senat `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_senat` holds: Build stage - Senate of the Republic of Poland, term XI, Poland: sitting days (block sitting_days) and votes (block votes) of finished sittings per month (measures ...:monthly, M) and per year (...:annual, A). Only periods in which the Senate sat have a row (no zero filling); the period of the sittings list's download date is provisional.
- And these declared checks hold: not_null(measure_key), accepted_values(measure_key), not_null(frequency), accepted_values(frequency), not_null(date_key), not_null(geography_key), accepted_values(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_senat.sql, warehouse/models/gold/_senat.yml

## GP-287 gold_stage.build_sw_statistics `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_sw_statistics` holds: Build stage — Prison Service monthly statistics (register PLG-032), block monthly: persons held on the last day of each month by category and of which women, by prison-service district (a breakdown of Poland), and capacity, persons held and occupancy rate in %, Poland, monthly from September 2020. Values and units as published; cells without a value are not loaded; licence unresolved (internal).
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_sw_statistics.sql, warehouse/models/gold/_sw_statistics.yml

## GP-288 gold_stage.build_ted_notices `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_ted_notices` holds: Build stage — TED notices of Polish buyers counted by publication month (complete months only), Poland and the voivodeships of the buyers (BT-507 NUTS codes), by form type and by notice type (each alone, the other at _T). One measure ted_notices:notices:notices, unit notices. Licence unresolved: internal.
- And these declared checks hold: not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_ted_notices.sql, warehouse/models/gold/_ted_notices.yml

## GP-289 gold_stage.build_ulc_airports `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_ulc_airports` holds: Build stage — ULC airport traffic (register PL-ENV-026): passengers handled and passenger flight operations in regular and charter traffic per quarter, per Polish airport (breakdown airport = ICAO code, geography = the airport's voivodeship) and for all listed airports (Poland, is_total). Values and units as published.
- And these declared checks hold: unique, not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_ulc_airports.sql, warehouse/models/gold/_ulc_airports.yml

## GP-290 gold_stage.build_un_sdg `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_un_sdg` holds: Build stage — UN Global SDG Indicators Database (register GL-018), block sdg_observations: every series of the newest release for Poland and the other 26 EU countries, one measure per SDG series code (unit as published), the disaggregation dimensions as the breakdown, annual, values as published; rows without a number, multi-year periods, missing-value statuses and nature N are not loaded; licence unresolved (internal).
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_un_sdg.sql, warehouse/models/gold/_un_sdg.yml

## GP-291 gold_stage.build_un_wpp `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_un_wpp` holds: Build stage — UN World Population Prospects observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_un_wpp.sql, warehouse/models/gold/_gold.yml

## GP-292 gold_stage.build_unctad `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_unctad` holds: Build stage — UNCTAD observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_unctad.sql, warehouse/models/gold/_gold.yml

## GP-293 gold_stage.build_undata `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_undata` holds: Build stage — UN Statistical Yearbook (UNdata): GDP in current prices, GDP per capita and real GDP growth, R&D expenditure, internet use and current health expenditure; EU27 members and World, the years the Yearbook prints. Values and units as published.
- And these declared checks hold: not_null(measure_key), not_null(date_key)

Evidence: warehouse/models/gold_stage/poc_build_undata.sql, warehouse/models/gold/_undata.yml

## GP-294 gold_stage.build_undp_hdr `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_undp_hdr` holds: Build stage — UNDP Human Development Report composite indices (newest report): HDI, life expectancy at birth, expected and mean years of schooling, GNI per capita (by sex), IHDI and GII; EU27 members and World, annual from 1990.
- And these declared checks hold: not_null(measure_key), not_null(date_key)

Evidence: warehouse/models/gold_stage/poc_build_undp_hdr.sql, warehouse/models/gold/_undp_hdr.yml

## GP-295 gold_stage.build_unece `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_unece` holds: Build stage — UNECE Statistical Database, economic statistics: unemployment rate (annual, monthly), consumer and producer price indices (annual, quarterly), gross average monthly wages, industrial production, population and employment, exchange rates and purchasing power parities (annual) and total employment (quarterly); the measures of macro poc_unece_measures for the 56 UNECE countries, the EU-27 and the euro area. Values and units as published.
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key)

Evidence: warehouse/models/gold_stage/poc_build_unece.sql, warehouse/models/gold/_unece.yml

## GP-296 gold_stage.build_unesco_uis `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_unesco_uis` holds: Build stage — UNESCO UIS observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_unesco_uis.sql, warehouse/models/gold/_gold.yml

## GP-297 gold_stage.build_unhcr `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_unhcr` holds: Build stage — UNHCR population observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_unhcr.sql, warehouse/models/gold/_gold.yml

## GP-298 gold_stage.build_uokik_decisions `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_uokik_decisions` holds: Build stage - decisions of the President of UOKiK per year of the decision date, Poland: in total and by subject-area category (block decisions), and the concentration decisions, number signature DKK (block concentration). One measure_key per breakdown, frequency A; years without a decision have no row; the year of the newest download is provisional.
- And these declared checks hold: unique, not_null(measure_key), not_null(frequency), accepted_values(frequency), not_null(date_key), not_null(geography_key), accepted_values(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_uokik_decisions.sql, warehouse/models/gold/_uokik_decisions.yml

## GP-299 gold_stage.build_uprp_statistics `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_uprp_statistics` holds: Build stage — UPRP industrial-property statistics (register EX-001), Poland, annual 2015 on: applications and rights granted or registered for inventions, utility models, trademarks and industrial designs (total, by procedure and origin as printed) and European patents validated in Poland, one measure per table and row, counts as published; the newest annual report holding a checked cell.
- And these declared checks hold: not_null(measure_key), not_null(geography_key), accepted_values(geography_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_uprp_statistics.sql, warehouse/models/gold/_uprp_statistics.yml

## GP-300 gold_stage.build_ure_prices `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_ure_prices` holds: Build stage — URE energy price indicators (register PL-ENV-020, #2870), Poland, block energy_prices: average electricity sale price on the competitive market (yearly and quarterly, separate measures), average household electricity price (yearly) and average purchase prices of imported natural gas (quarterly, EU/EFTA and other states); values and units as published (PLN/MWh, PLN/kWh, PLN/m3).
- And these declared checks hold: not_null(measure_key), not_null(geography_key), accepted_values(geography_key), not_null(date_key), not_null(frequency), accepted_values(frequency), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_ure_prices.sql, warehouse/models/gold/_ure_prices.yml

## GP-301 gold_stage.build_uzp_bzp `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_uzp_bzp` holds: Build stage — BZP contract and result notices by publication month (complete months only), Poland and the voivodeship of the contracting authority: uzp_bzp:notices:notices (notices, breakdown notice_type with _T) and uzp_bzp:notices:<currency>:contract_value (sum of the contract values reported by the month's result notices, as published). Licence unresolved: internal.
- And these declared checks hold: not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_uzp_bzp.sql, warehouse/models/gold/_uzp_bzp.yml

## GP-302 gold_stage.build_wdi `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_wdi` holds: Build stage — World Bank WDI observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_wdi.sql, warehouse/models/gold/_gold.yml

## GP-303 gold_stage.build_wgi `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_wgi` holds: Build stage — World Bank WGI observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_wgi.sql, warehouse/models/gold/_gold.yml

## GP-304 gold_stage.build_who `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_who` holds: Build stage — WHO observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_who.sql, warehouse/models/gold/_gold.yml

## GP-305 gold_stage.build_wipo_ip_stats `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_wipo_ip_stats` holds: Build stage — WIPO IP Statistics (register GL-032), annual 2000-2022 in the files of 2024: patent publications and grants per technology field (with a total of the fields) and industrial designs in applications and registrations per Locarno class, each by filing office and, as a separate measure, by applicant origin; counts as published, summed over the other side (origins or offices); licence restricted (internal).
- And these declared checks hold: not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_wipo_ip_stats.sql, warehouse/models/gold/_wipo_ip_stats.yml

## GP-306 gold_stage.build_wody_polskie_apgw `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_wody_polskie_apgw` holds: Build stage — Wody Polskie water-management planning data (register PL-ENV-013), block water_bodies, annual (date_key = 1 January of the plan cycle's edition year; 2023 for the 2nd update): reference-data counts of the surface water bodies (JCWP) by category and of the groundwater bodies (JCWPd), and the sum of their published areas (km²; lake, transitional, coastal and groundwater), for Poland by river basin district and, for the surface counts, per voivodeship named in the body's published list (wholly or partly in the voivodeship). Licence cc_by_4_0_wody_polskie_apgw.
- And these declared checks hold: not_null(measure_key), not_null(geography_key), not_null(date_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_wody_polskie_apgw.sql, warehouse/models/gold/_wody_polskie_apgw.yml

## GP-307 gold_stage.build_world_bank_edstats `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_world_bank_edstats` holds: Build stage — World Bank EdStats PISA observations in the common shape, one row per series and period.
- And test `world_bank_edstats_value_range` passes: OECD PISA mean scores (World Bank EdStats republication, gold.build_world_bank_edstats): every value lies within the plausible range of the PISA scale for a country mean. Measured 257.4 to 615.6 over all economies and cycles 2000-2018 (Dev trial 43291944406); the bounds catch scale or unit errors, …

Evidence: warehouse/models/gold_stage/poc_build_world_bank_edstats.sql, warehouse/models/gold/_gold.yml

## GP-308 gold_stage.build_world_bank_es `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_world_bank_es` holds: Build stage — World Bank Enterprise Surveys (register GL-010) via World Bank Data360 WB_ES, block wb_es: the all-firms indicators (WB_ES_T_*) of every economy and survey year, totals only (sector, firm size and other breakdowns '_T'), one measure per indicator and published unit (% of firms, %, days, index, score, count, years, hours, weeks, months), annual with irregular survey years, values as published; breakdowns and the manufacturing- or services-only indicators stay in Silver; licence unresolved (internal).
- And these declared checks hold: not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(value)

Evidence: warehouse/models/gold_stage/poc_build_world_bank_es.sql, warehouse/models/gold/_world_bank_es.yml

## GP-309 gold_stage.build_world_bank_gem `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_world_bank_gem` holds: Build stage — World Bank Global Economic Monitor observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_world_bank_gem.sql, warehouse/models/gold/_gold.yml

## GP-310 gold_stage.build_wto_stats `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_wto_stats` holds: Build stage — WTO Stats, OECD-WTO BaTIS BPM6 (register GL-020): Poland's annual trade in services by partner, total services and the twelve EBOPS 2010 main items, exports and imports, final and balanced values as separate measures, in millions of US dollars as published. Partner World is the total.
- And these declared checks hold: unique, not_null(measure_key), not_null(date_key), not_null(geography_key), not_null(value), not_null(observation_status_key), accepted_values(observation_status_key)

Evidence: warehouse/models/gold_stage/poc_build_wto_stats.sql, warehouse/models/gold/_wto_stats.yml

## GP-311 gold_stage.build_xbrl_filings `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_xbrl_filings` holds: Build stage — ESEF annual financial reports of Polish issuers held by filings.xbrl.org, by year of period end: filings (language versions and refilings each count) and issuers (distinct LEI) as two measures, Poland, annual. Counts what the repository holds, which it says is not complete. Licence unresolved: internal.
- And these declared checks hold: not_null(measure_key), not_null(date_key)
- And test `xbrl_filings_value_range` passes: xbrl_filings build stage (gold.build_xbrl_filings): every count is a whole number between 1 and 1,500 a year, and a year never has more issuers than filings. Poland has about 400 issuers on the regulated market and the repository holds at most a few hundred filings a year (Dev trial, …

Evidence: warehouse/models/gold_stage/poc_build_xbrl_filings.sql, warehouse/models/gold/_xbrl_filings.yml

## GP-312 gold_stage.build_zus_psz `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_zus_psz` holds: Build stage — ZUS PSZ observations in the common shape, one row per series and period.

Evidence: warehouse/models/gold_stage/poc_build_zus_psz.sql, warehouse/models/gold/_gold.yml

## GP-313 gold_stage.build_zus_yearbook `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.build_zus_yearbook` holds: Gold build stage of the ZUS social insurance statistical yearbook (register PLS-010): blocks payers_voiv and insured_voiv, annual (31 December), Poland and the 16 voivodeships, from silver.zus_yearbook_tables; values, units and scale as published (D33). Registered in warehouse/macros/sources/zus_yearbook.sql.

Evidence: warehouse/models/gold_stage/poc_build_zus_yearbook.sql, warehouse/models/gold/_zus_yearbook.yml

## GP-314 gold_stage.gios_air_verified `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.gios_air_verified` holds: Aggregates of the verified hourly values of GIOŚ's yearly archive (silver.gios_air_archive_values, #3119) for the build stage: daily means for Poland (block air_verified_daily, at least 10 station-days of at least 18 hourly values) and monthly means for Poland and the voivodeships (block air_verified_monthly, station-months with at least 75 % of their days; Poland at least 10 stations). Grain: block_id × indicator × area × date_key.
- And these declared checks hold: unique, not_null(block_id), accepted_values(block_id), not_null(indicator), accepted_values(indicator), not_null(area), not_null(date_key), not_null(value), not_null(raw_sha256)

Evidence: warehouse/models/gold_stage/poc_gios_air_verified.sql, warehouse/models/gold/_gios_air_quality.yml

## GP-315 gold_stage.grain_check `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.grain_check` holds: Duplicate series and period rows of the build stages, one row per duplicated key with the source codes behind it. Empty when the grain holds.
- And these declared checks hold: gold_grain

Evidence: warehouse/models/gold_stage/poc_grain_check.sql, warehouse/models/gold/_gold.yml

## GP-316 gold_stage.map_geography `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.map_geography` holds: Every source geography code → geography_key (unmatched → _X, matched = false).
- And these declared checks hold: gold_grain, not_null(source_code), not_null(geography_key), relationships(geography_key)

Evidence: warehouse/models/gold_stage/poc_map_geography.sql, warehouse/models/gold/_gold.yml

## GP-317 gold_stage.prg_address_counts `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.prg_address_counts` holds: Address points of the newest PRG national address package (silver.prg_address_points) per area: gmina (the point's 7-digit TERC code), powiat (4 digits), voivodeship (2 digits) and Poland (PL). Grain unit_level × area_code (tests/gugik_prg_address_counts_complete.sql checks it with the areas). Read by the build stage poc_build_prg (block punkty_adresowe) through poc_optional_ref.
- And these declared checks hold: not_null(unit_level), accepted_values(unit_level), not_null(area_code), not_null(address_points), not_null(raw_sha256), accepted_values(packages)
- And test `gugik_prg_address_counts_complete` passes: GUGiK PRG address counts (gold.prg_address_counts, #3106): one row per unit_level × area_code, Poland once, all 16 voivodeships (TERC 02 … 32), every powiat and voivodeship code made of its gmina codes, and Poland equal to the points counted (a point without a gmina code counts for Poland only, so …

Evidence: warehouse/models/gold_stage/poc_prg_address_counts.sql, warehouse/models/gold/_gugik_prg.yml

## GP-318 gold_stage.src_dbw `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.src_dbw` holds: Extraction stage (Python model) — the activated DBW blocks' Silver rows, read from their files only.

Evidence: warehouse/models/gold_stage/poc_src_dbw.py, warehouse/models/gold/_gus_dbw.yml

## GP-319 gold_stage.src_dbw_dictionary `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.src_dbw_dictionary` holds: Extraction stage (Python model) — the label dictionaries of the activated DBW blocks' files.

Evidence: warehouse/models/gold_stage/poc_src_dbw_dictionary.py, warehouse/models/gold/_gus_dbw.yml

## GP-320 gold_stage.src_eurostat `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.src_eurostat` holds: Extraction stage (Python model) — the activated Eurostat datasets' Silver rows, read from their files only.

Evidence: warehouse/models/gold_stage/poc_src_eurostat.py, warehouse/models/gold/_eurostat.yml

## GP-321 gold_stage.map_age `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.map_age` holds: Source age codes → seed age (age_key): one row per source_system, source_dimension and source_code, with match_type and evidence. Only exact rows set the conformed key (P3 PR 3 and PR 4). A code whose label states its bounds is exact; GUS's economic age groups (przedprodukcyjny, produkcyjny, mobilny, niemobilny, poprodukcyjny) and the sex-dependent classes (18-59/64) are broader, narrower or partial; durations, cohorts and class names without bounds have no row (so they are _X). Eurostat's AGE code list for the dimension `age`, the GUS DBW age dimensions of the persons counted (not the spouses', parents' or carers' age dimensions, which share a block with another age dimension, nor vehicles or ships), the GUS BDL label positions read as age (`<subgroup>:n<k>`, listed by review), and the age breakdowns of the dbt sources.
- And these declared checks hold: unique, not_null(source_system), relationships(source_system), not_null(source_dimension), not_null(source_code), not_null(age_key), not_null(match_type), accepted_values(match_type), not_null(evidence)
- And test `map_exact_synonyms` passes: Promotion maps (Gold redesign P3, #3649): two codes of one source dimension that map exact to the same member (Eurostat's Y0 and Y_LT1, Y_LE4 and Y_LT5: synonyms in one code list). Allowed, since a dataset uses one of them; listed so the combination dimension (P3 PR 3 and PR 4) can check that no …
- And test `map_promotion_keys` passes: Promotion maps (Gold redesign P3, #3649; docs/model.md "Source-specific dimensions", rule 5): every row of gold_stage.map_sex and map_age names a member of its seed (sex, age). _X is not a target: it is what a source code without a row becomes, so a row naming it says nothing a missing row would …

Evidence: warehouse/models/gold_stage/seed_rows/map_age.sql, warehouse/models/gold_stage/seed_rows/_seed_rows.yml

## GP-322 gold_stage.map_sex `observed`
- Given its Silver and seed inputs
- When the dbt Gold staging build runs
- Then `gold_stage.map_sex` holds: Source sex codes → seed sex (sex_key): one row per source_system, source_dimension and source_code, with match_type and evidence. Only exact rows set the conformed key (P3 PR 3 and PR 4). Eurostat's full SEX code list (DIFF, the difference between males and females, has no row), the GUS DBW sex dimensions by dimension id and position id (curated dbt build_dbw by dimension name and label), the GUS BDL label positions that hold "kobiety" or "mężczyźni" (`<subgroup>:n<k>`), and the sex breakdowns of the dbt sources.
- And these declared checks hold: unique, not_null(source_system), relationships(source_system), not_null(source_dimension), not_null(source_code), not_null(sex_key), not_null(match_type), accepted_values(match_type), not_null(evidence)
- And test `map_exact_synonyms` passes: Promotion maps (Gold redesign P3, #3649): two codes of one source dimension that map exact to the same member (Eurostat's Y0 and Y_LT1, Y_LE4 and Y_LT5: synonyms in one code list). Allowed, since a dataset uses one of them; listed so the combination dimension (P3 PR 3 and PR 4) can check that no …
- And test `map_promotion_keys` passes: Promotion maps (Gold redesign P3, #3649; docs/model.md "Source-specific dimensions", rule 5): every row of gold_stage.map_sex and map_age names a member of its seed (sex, age). _X is not a target: it is what a source code without a row becomes, so a row naming it says nothing a missing row would …

Evidence: warehouse/models/gold_stage/seed_rows/map_sex.sql, warehouse/models/gold_stage/seed_rows/_seed_rows.yml

## GP-323 entity gold_bis_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the BIS Data Portal selections, by rule (docs/gold-coverage.md): every row of silver.bis_observations with a value, every selection, series and area, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relations: silver the data files of silver.bis_observations (selection × series × period) geo_map gold.map_geography rows of BIS (source_code, geography_key) measure_key = bis:bis_observations:<unit>:<selection>:<series codes>@<FREQ>: the series key as the BIS publishes it without FREQ and the area dimension (REF_AREA, or BORROWERS_CTY in the credit dataflows), codes joined by '.' in the dataflow's dimension order.

Evidence: warehouse/entity/gold_bis_build.sql

## GP-324 entity gold_breakdown `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold source combination dimension of ONE block (Gold redesign P3, #3649; docs/model.md "Source-specific dimensions on subject facts", rule 2): one row per distinct breakdown of each dataset of the block (the block, or the finer part of it the source declares; `combinations`: gold_breakdown_combinations.sql), keyed by breakdown_sk, with the codes of its slots in the dataset's own dimension order (gold.<source>_breakdown_slot names each slot's dimension), the conformed sex and age keys mapped so far (`_Z` no such slot, `_T` the source's total, `_X` a code without an exact map row) and the total flag. slot_<n>_label only where the build stage gives labels (breakdown_label_json: GUS BDL, whose codes are its labels, and the sources that name their codes); Eurostat and GUS DBW names are in gold.<source>_breakdown_member.

Evidence: warehouse/entity/gold_breakdown.sql

## GP-325 entity gold_breakdown_combinations `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Source combination dimension of ONE block, step 1 (Gold redesign P3, #3649; docs/model.md "Source-specific dimensions on subject facts"): one row per distinct breakdown of each dataset of the block's build stage (`build`), the input of gold_series.sql, gold_observations.sql and of the three tables gold_breakdown.sql, gold_breakdown_slot.sql and gold_breakdown_member.sql.

Evidence: warehouse/entity/gold_breakdown_combinations.sql

## GP-326 entity gold_breakdown_labels `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Names of a block's breakdown dimensions and codes for gold_breakdown_slot.sql and gold_breakdown_member.sql (Gold redesign P3, #3649), for a source without a code list to read: none (its build stage gives the labels it has in breakdown_label_json). Columns: kind (dimension | code), dimension_id, code, label.

Evidence: warehouse/entity/gold_breakdown_labels.sql

## GP-327 entity gold_breakdown_member `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold members of the source combination dimension of ONE block (Gold redesign P3, #3649; docs/model.md "Source-specific dimensions on subject facts", rule 2): one row per code of a slot of gold.<source>_breakdown, per dataset of the block (the block, or the finer part of it the source declares), from `combinations` (gold_breakdown_combinations.sql), with member_sk poc_sk('breakdown_member', [source_system, dataset_key, dimension_id, code]) label the build stage's label (breakdown_label_json), else the source's code list (`breakdown_labels`: Eurostat's code lists by dimension, GUS DBW's dictionary by position id, which is unique across dimensions); GUS BDL's codes are its labels is_total the code stands in a total combination, or its exact map row says `_T` promoted_to the conformed dimension of the slot (sex, age), when gold_stage.map_<dim> lists the dimension (`promotion`: the source's …

Evidence: warehouse/entity/gold_breakdown_member.sql

## GP-328 entity gold_breakdown_slot `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold slots of the source combination dimension of ONE block (Gold redesign P3, #3649; docs/model.md "Source-specific dimensions on subject facts", rules 2 and 3): one row per slot of each dataset of the block (the block, or the finer part of it the source declares: gold_breakdown_combinations.sql), with the dimension it holds (the build stage's dimension id: Eurostat's dimension, GUS DBW's dimension id, GUS BDL's label position n<k>), its name where the source gives one (`breakdown_labels`, made per source from its code lists; none for Eurostat and GUS BDL) and the conformed dimension it is promoted to (sex, age; a dimension with a row in gold_stage.map_sex or map_age: `promotion`, the source's rows of both, scoped to the block where the source names `<block>:<dimension>`), from `combinations` (gold_breakdown_combinations.sql).

Evidence: warehouse/entity/gold_breakdown_slot.sql

## GP-329 entity gold_cez_ari_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the Centrum e-Zdrowia ARI report (register PLS-039, dane.gov.pl dataset 3413), by rule (docs/gold-coverage.md): every ARI count of silver.cez_ari_weekly in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Weekly periods go to the per-block tables with their own frequency (D35 (4)); the curated fact_* tables have no weekly fact, so this source has no poc_build stage and no KPI yet (playbook "Time").

Evidence: warehouse/entity/gold_cez_ari_build.sql

## GP-330 entity gold_cez_care_reports_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the Centrum e-Zdrowia MZ-06 and MZ-11 statements (register PLS-040), by rule (docs/gold-coverage.md; rule in docs/sources/cez_care_reports.md "Gold by rule"): every published value of silver.cez_care_values, all thirteen tables and every report year, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block.

Evidence: warehouse/entity/gold_cez_care_reports_build.sql

## GP-331 entity gold_curated_combinations `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Curated feed (gold.facts, warehouse/facts.py; Gold redesign P4 PR 5, #3665 choices 3, 4 and 7): the key of the source combination dimension of every dataset and breakdown text of ONE curated block (`build`: a registered dbt build stage gold_stage.build_*, the common observation shape), read by gold_observations.sql as `combinations`. The same formula as dbt's gold.dim_breakdown and gold.dim_series (poc_breakdown_sk(), macros/poc_keys.sql): poc_sk('breakdown', [source_system, dataset_key, canonical]), canonical = the text's (dimension id, code) pairs sorted, written `dim=code`, joined by `;`, with `\`, `;` and `=` escaped by a backslash ('' for no pairs). The dataset is poc_breakdown_dataset_key() (macros/source_registration.sql): warehouse/facts.py puts the registrations' expression in place of the marked default, as it does in gold_observations.sql.

Evidence: warehouse/entity/gold_curated_combinations.sql

## GP-332 entity gold_ecb_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the ECB Data Portal selections, by rule (docs/gold-coverage.md): every row of silver.ecb_observations with a value, every selection, series and area, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relations: silver the data files of silver.ecb_observations (selection × series × period, newest copy) geo_map gold.map_geography rows of ECB (ISO alpha-2 countries; U2, I8, I9, B6, B0, D0 aggregates) measure_key = ecb:ecb_observations:<unit>:<dataflow>:<series codes>@<freq>: the series key as the ECB publishes it without FREQ and REF_AREA, codes joined by '.' in the dataflow's dimension order (EXR keeps its currency and its reference currency, BSI its item, data type and suffix …). Every other dimension defines the measure, as for BIS, so no series has a breakdown.

Evidence: warehouse/entity/gold_ecb_build.sql

## GP-333 entity gold_eea_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the EEA greenhouse gas inventory (GovReg), by rule (docs/gold-coverage.md): every row of silver.eea_ghg_inventory with a value, every reporting format, pollutant, sector and country, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relations: silver the data files of silver.eea_ghg_inventory (country × format × pollutant × sector × year) geo_map gold.map_geography rows of EEA (ISO 3166-1 alpha-2 as published → country) measure_key = eea:eea_ghg_inventory:<unit>:<format>:<pollutant>:<sector code>@A: the reporting format, the pollutant (or "All greenhouse gases - (CO2 equivalent)") and the CRF sector define the measure, names and codes as published ('|' becomes '/'); no breakdowns.

Evidence: warehouse/entity/gold_eea_build.sql

## GP-334 entity gold_entsog_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the ENTSOG Transparency Platform physical gas flows, by rule (docs/gold-coverage.md): every daily value of silver.entsog_physical_flow, per point and direction, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relations: silver the data files of silver.entsog_physical_flow (operator × point × direction × gas day) geo_map gold.map_geography rows of ENTSOG (operator key -> area; PL-TSO-0002 = Poland) measure_key = entsog:entsog_physical_flow:kWh/d:<entry|exit>@D: the indicator (physical flow) and the direction are the measure; the point is the breakdown. Points are never summed here: the curated stage builds the totals and the point groups, with its completeness rule.

Evidence: warehouse/entity/gold_entsog_build.sql

## GP-335 entity gold_eurostat_breakdown_labels `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Names of one Eurostat dataset's breakdown codes for gold_breakdown_member.sql (Gold redesign P3, #3649): the English name of each code of the code list that enumerates the dimension in this dataset (silver.eurostat_dimensions and eurostat_codes, the lookups `dims` and `codes`). Eurostat structures give no dimension names, so there is no `dimension` row. Relations: combinations (gold_breakdown_combinations.sql, for the block id), dims, codes.

Evidence: warehouse/entity/gold_eurostat_breakdown_labels.sql

## GP-336 entity gold_eurostat_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of ONE Eurostat dataset, by rule (docs/gold-coverage.md): every row of the dataset's Silver file with a value, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to one Silver file at a time, after the two steps that make the tables `dimension_sets` (gold_eurostat_dimension_sets.sql: the measure and total rules) and `measure_names` (gold_eurostat_measure_names.sql). Relations: silver the dataset's file of silver.eurostat_observations geo_map gold.map_geography rows of Eurostat (source_code, geography_key) flows, codes silver.eurostat_dataflows / eurostat_codes (names) Every row is shaped on its own with these small lookups: nothing is grouped by series, so memory does not grow with the number of series.

Evidence: warehouse/entity/gold_eurostat_build.sql

## GP-337 entity gold_eurostat_dimension_sets `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of one Eurostat dataset, step 1 (docs/gold-coverage.md): one row per dimension list of the dataset (one in practice) with the positions of its measure-defining and breakdown dimensions and each breakdown dimension's total code. Kept as the table `dimension_sets` for the next steps, so the planner knows it is tiny (as a CTE it was taken for a table as large as the dataset and AVIA_TF_ACA filled 75 GB of temp space, Dev trials 43244012890 and 43251674524).

Evidence: warehouse/entity/gold_eurostat_dimension_sets.sql

## GP-338 entity gold_eurostat_measure_names `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of one Eurostat dataset, step 2 (docs/gold-coverage.md): the names of the dataset's measures, one row per frequency × unit × measure codes, from the dataset's code lists. Kept as the table `measure_names` for the last step. Measures are few whatever the number of series. Relations: silver, dimension_sets (step 1), dims and codes (silver.eurostat_dimensions / eurostat_codes).

Evidence: warehouse/entity/gold_eurostat_measure_names.sql

## GP-339 entity gold_faostat_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the FAOSTAT bulk domains, by rule (docs/gold-coverage.md): every row of silver.faostat_observations with a value, every domain, item, element, source and area, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block.

Evidence: warehouse/entity/gold_faostat_build.sql

## GP-340 entity gold_gddkia_gpr_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of GDDKiA's traffic census GPR (register PL-ENV-022), by rule (docs/gold-coverage.md; rule in docs/sources/gddkia_gpr.md "Gold by rule"): every published value of silver.gddkia_gpr_sdrr, the average annual daily traffic (SDRR) of each measured section and vehicle class and each section's length, national roads (dk) and voivodeship roads (dw), every edition Bronze keeps, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block.

Evidence: warehouse/entity/gold_gddkia_gpr_build.sql

## GP-341 entity gold_gdelt_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the GDELT DOC 2.0 API timelines (register CD-030, topics layer O32), by rule (docs/gold-coverage.md): every point of silver.gdelt_daily in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. The curated fact_* tables take no attention signal, so this source has no poc_build stage and no KPI (docs/sources/gdelt.md "Gold by rule"). Relation `silver`: the data files of silver.gdelt_daily (topic query × mode × day).

Evidence: warehouse/entity/gold_gdelt_build.sql

## GP-342 entity gold_geography `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold geography codes of ONE block (docs/gold-coverage.md): one row per source geography code the block's build stage (`build`) holds, with the area it was mapped to (`_X`: unmatched, `_Z`: the block has no geography) and its points. warehouse/observations.py compares these rows with gold.map_geography, so a changed mapping rebuilds only the blocks that hold the code; it is also the list of unmatched codes per block.

Evidence: warehouse/entity/gold_geography.sql

## GP-343 entity gold_gus_bdl_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of ONE GUS BDL subgroup, by rule (docs/gold-coverage.md): every row of the subgroup's Silver file with a value, every year and every territorial level, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to one Silver file, after the steps that make the tables `signs` (gold_gus_bdl_signs.sql: the no-value signs), `labels` (gold_gus_bdl_labels.sql: period, measure and total rules), `units` (gold_gus_bdl_units.sql: the area of each unit) and `cells` (gold_gus_bdl_cells.sql: cells an area gets from a second unit). Relations: silver the subgroup's file of silver.bdl_observations names gold.coverage rows of GUS BDL (block_id, block_name) Every row is shaped on its own with these lookups: nothing is grouped or ranked by series here.

Evidence: warehouse/entity/gold_gus_bdl_build.sql

## GP-344 entity gold_gus_bdl_cells `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of one GUS BDL subgroup, step 4 (docs/gold-coverage.md): the cells (series × year) an area gets from more than one of its units, one row per cell of a unit that is not the first to have it. Kept as the table `cells`; a subgroup whose areas have one unit each gives no rows. Relations: silver, units (step 3), signs (step 1). The units of an area are taken in the order of gold_gus_bdl_units.sql (`place`): the first unit that has a cell gives the area its value. The same cell of a later unit is listed here and stays in Gold under `_X` and the unit's own code, whatever its value: no row is dropped and no value is chosen between two units. A cell only a later unit has goes to the area like any other row and is not listed.

Evidence: warehouse/entity/gold_gus_bdl_cells.sql

## GP-345 entity gold_gus_bdl_labels `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of one GUS BDL subgroup, step 2 (docs/gold-coverage.md): one row per variable of the subgroup as its Silver file holds it (`dimension_values`: the labels n1…n5 as a JSON array), with what the labels say. Kept as the table `labels` for the next steps, so every observation is shaped on its own by one small join. The rule of poc_build_bdl.sql, read from the subgroup's own file: period = a first label that names a period is the period, not a breakdown, and the labels shift left: "styczeń" … "grudzień": monthly; "1 kwartał" … "4 kwartał": quarterly; "pierwsze półrocze", "drugie półrocze": half-yearly (S, 1 January and 1 July); "rok": annual. Quarters, half-years and months are loaded beside each other: the frequency is part of the measure key.

Evidence: warehouse/entity/gold_gus_bdl_labels.sql

## GP-346 entity gold_gus_bdl_map `observed`
- Given a Silver block of the source
- When the block writer runs
- Then GUS BDL geography map for the per-block Gold build (docs/gold-coverage.md): source code -> geography_key, one row per code, and whether the code is the area's own TERYT code (`own_code`; false for a code TERYT has changed since, which the map places on the current unit: a gmina before it got town rights). Run once per run by warehouse/observations.py over the source's lookups; the build stage and the builder's check of a changed map both read this result. Relations: geo_map gold.map_geography rows of GUS BDL (source_code, geography_key) bdl_units silver.bdl_units (unit_id, name, level) A BDL unit id carries the TERYT code of its area (positions 3-4 voivodeship, 8-9 powiat, 10-11 gmina, 12 gmina type), so Poland, a voivodeship, a powiat and a gmina are mapped by that code, through the map's rows of the 7-digit TERYT codes (the website export's codes, generated from TERYT).

Evidence: warehouse/entity/gold_gus_bdl_map.sql

## GP-347 entity gold_gus_bdl_not_loaded `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Rows of ONE GUS BDL subgroup's Silver file that gold_gus_bdl_build.sql does not load, counted by the reason (docs/gold-coverage.md, gate "Rows against Silver"): the Silver rows are the Gold rows plus these. Same relations and steps as the build stage; the conditions are the build stage's.

Evidence: warehouse/entity/gold_gus_bdl_not_loaded.sql

## GP-348 entity gold_gus_bdl_signs `observed`
- Given a Silver block of the source
- When the block writer runs
- Then GUS BDL no-value signs (docs/gold-coverage.md; #2788, #2806, #2852), kept as the table `signs` for the steps of the build stage: a 0 under one of these is a cell without a value and is not loaded; a number other than 0 under such a sign is kept. The website export carries the sign, the API its attribute id (/attributes: 4 and 91 = x, 14 = X, 50 = n). x, X "brak informacji, konieczność zachowania tajemnicy statystycznej lub wypełnienie pozycji jest niemożliwe albo niecelowe" n "dana jeszcze niedostępna" Not here, so kept as published: z/Z (a significant zero), a/A (below the presentation format) and the API's id 0 (blank sign).

Evidence: warehouse/entity/gold_gus_bdl_signs.sql

## GP-349 entity gold_gus_bdl_units `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of one GUS BDL subgroup, step 3 (docs/gold-coverage.md): one row per territorial unit of the subgroup (code + name, the Silver grain) with the area it maps to and its place among the units of that area. Kept as the table `units`. Relations: silver; geo_map (the result of gold_gus_bdl_map.sql: source_code, geography_key); bdl_units (silver.bdl_units: unit_id, name, level). A unit is mapped by its code: the 12-character BDL unit id or the 7-digit TERYT code of the older website exports (Poland, voivodeship, powiat, gmina). BDL publishes one area under several units, and two rows under one area would repeat series_key × date_key, so the units of an area have an order, decided by rule and never by row order: 1. the area's own unit before a stand-in: a BDL region (level 3) or macroregion (level 1) that the map places on a voivodeship comes after the voivodeship's unit 2.

Evidence: warehouse/entity/gold_gus_bdl_units.sql

## GP-350 entity gold_gus_dbw_areas `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Step of the GUS DBW Gold build: the block's territorial dimension and its positions as areas. DBW has no territorial codes: a position is an id with a name ("POLSKA", "DOLNOŚLĄSKIE", "REGION DOLNOŚLĄSKIE", "MAKROREGION POŁUDNIOWY", "PODREGION KRAKOWSKI", "Powiat bielski"). The territorial dimension is the dimension slot with the most positions named like Polish areas (then the largest share of them, then the first slot): a slot of countries that only holds "Polska" loses to the slot of the reporting area. The rule reads the block's own dictionary only, so a changed geography map changes keys, never the slot.

Evidence: warehouse/entity/gold_gus_dbw_areas.sql

## GP-351 entity gold_gus_dbw_breakdown_labels `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Names of one GUS DBW block's breakdown dimensions and positions for gold_breakdown_slot.sql and gold_breakdown_member.sql (Gold redesign P3, #3649), from the dictionary files of its Silver files (`dictionary`: bronze.dbw_dictionary_items; columns id_wymiar_<n> name dimension ids, id_pozycja_<n> position ids). Where the files word a label differently, the newest file's wording is taken, as gold_gus_dbw_labels.sql does.

Evidence: warehouse/entity/gold_gus_dbw_breakdown_labels.sql

## GP-352 entity gold_gus_dbw_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of ONE GUS DBW block, by rule (docs/gold-coverage.md): every row of the block's Silver files with a value, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). A block is indicator × cross-section × presentation × periodicity; its Silver files are one per year (or one file). Applied by warehouse/observations.py after the steps that make the small tables it reads: labels (gold_gus_dbw_labels.sql) the block's dictionary: names of its ids periods (gold_gus_dbw_periods.sql) period id → frequency and first month areas, shape (gold_gus_dbw_areas.sql, gold_gus_dbw_shape.sql) the territorial slot, totals, sex twins (gold_gus_dbw_twins.sql) rows of a NUTS twin that repeat a voivodeship row Every row is shaped on its own with these small tables: nothing is grouped by series.

Evidence: warehouse/entity/gold_gus_dbw_build.sql

## GP-353 entity gold_gus_dbw_labels `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Step of the GUS DBW Gold build (docs/gold-coverage.md): the labels of the ids one block uses, from the dictionary files of its Silver files (`dictionary`: the block's files of bronze.dbw_dictionary_items; every DBW bulk file carries the labels of its own ids). One row per dictionary column and id. Where the block's files word a label differently, the wording of the newest file is taken (file ids sort by year). Only this step reads the dictionary files.

Evidence: warehouse/entity/gold_gus_dbw_labels.sql

## GP-354 entity gold_gus_dbw_not_loaded `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Rows of ONE GUS DBW block's Silver files that gold_gus_dbw_build.sql does not load, counted by the reason (docs/gold-coverage.md, gate "Rows against Silver"): the Silver rows are the Gold rows plus these. Same relations and preparation steps as the build stage (periods, twins); the conditions are the build stage's, checked in this order: empty value wartosc is empty zero with a no-value sign 0 with id_brak_wartosci other than 253 "Nie dotyczy" confidential zero 0 with id_tajnosci other than 43 "Dane jawne" period not on the calendar a period gold_gus_dbw_periods.sql gives no frequency (a cumulative period that starts in July, a part-year worded as annual; D45), or a year outside 1000 to 9999 twin of a voivodeship a NUTS twin row equal to its voivodeship's row (gold_gus_dbw_twins.sql)

Evidence: warehouse/entity/gold_gus_dbw_not_loaded.sql

## GP-355 entity gold_gus_dbw_periods `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Step of the GUS DBW Gold build: the block's period ids (id_okres) placed on the calendar. DBW words a period as `<cycle> - <kind of data> - <name>` ("miesiąc - dane miesięczne - styczeń", "kwartał - dane kwartalne - 1 kwartał", "rok - dane roczne - rok", "co dwa lata - dane roczne - rok"); the year is the row's id_daty. The frequency is the spacing of the observations, the first month comes from the name: dane roczne + rok → A; dane półroczne + N półrocze → S; dane kwartalne + N kwartał → Q; dane miesięczne + month → M (also when the cycle is a year or a quarter: a monthly figure taken once a year or once a quarter; the cycle then becomes part of the measure key, cycle_frequency).

Evidence: warehouse/entity/gold_gus_dbw_periods.sql

## GP-356 entity gold_gus_dbw_shape `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Step of the GUS DBW Gold build: one row with what every row of the block needs besides its own ids. territory_slot the dimension slot that is the territory (gold_gus_dbw_areas.sql); null: none totals positions that are the total of their dimension, as '<slot>:<position id>': named "ogółem" or "razem" (also behind a code, "0 - OGÓŁEM"), or the only position of the slot men, women, sex_totals positions named "mężczyźni", "kobiety", and the total of a dimension "Płeć"

Evidence: warehouse/entity/gold_gus_dbw_shape.sql

## GP-357 entity gold_gus_dbw_twins `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Step of the GUS DBW Gold build: the rows of a NUTS twin that repeat a voivodeship row. Some DBW cross-sections ("Polska, makroregiony, województwa, regiony") list a voivodeship and the NUTS region or macroregion that is the same area ("DOLNOŚLĄSKIE" and "REGION DOLNOŚLĄSKIE", "MAZOWIECKIE" and "MAKROREGION WOJEWÓDZTWO MAZOWIECKIE"). Gold has one area for both (the voivodeship, docs/model.md), so the twin's row would repeat the key of the voivodeship's row. The rule of the curated poc_build_dbw (#2759), with a guard: a twin row is left out only when the same file holds the voivodeship's row for the same presentation, period, year and other positions WITH THE SAME VALUE. A twin row with another value is kept, repeats the key and rejects the block (warehouse/observations.py): nothing is picked.

Evidence: warehouse/entity/gold_gus_dbw_twins.sql

## GP-358 entity gold_gus_psr2020_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the GUS PSR 2020 national tables, by rule (docs/gold-coverage.md; #2922): every value of silver.gus_psr2020_matrix (part 1 of "Charakterystyka gospodarstw rolnych w 2020 r.", TABL. 2 to 12: the characteristics matrices TABL. 3 to 9, 11 and 12, census 2020, and TABL. 2 and 10; the national tables of the "Raport z wyników" annex, aneks_01 ... aneks_33, censuses 2010 and 2020; Poland) in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block.

Evidence: warehouse/entity/gold_gus_psr2020_build.sql

## GP-359 entity gold_ilostat_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the ILOSTAT indicator files, by rule (docs/gold-coverage.md): every row of silver.ilostat_observations with a value, every indicator, area, sex, classification and survey, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relations: silver the data files of silver.ilostat_observations (indicator file × series × period) geo_map gold.map_geography rows of ILOSTAT (ISO 3166 alpha-3 → country) measure_key = ilostat:ilostat_observations:<unit>:<indicator>@<FREQ>: an indicator of one frequency is one measure (the file is the indicator and the frequency, so the annual and the quarterly unemployment rate are two measures).

Evidence: warehouse/entity/gold_ilostat_build.sql

## GP-360 entity gold_iso3166_numeric `observed`
- Given a Silver block of the source
- When the block writer runs
- Then ISO 3166-1 numeric -> alpha-3, all 249 entries (from the iso-codes data of the Debian project as shipped by pycountry): the code correspondence the per-block map models use for UN M49 country codes (the UN Statistics Division assigns M49 country codes as the ISO 3166-1 numeric codes). Not a model of its own: warehouse/observations.py creates it as the view `iso3166_numeric` for the map models of the sources that name it in `map_views` (gold_undata_map.sql, gold_who_map.sql), and its text is part of those sources' recipes.

Evidence: warehouse/entity/gold_iso3166_numeric.sql

## GP-361 entity gold_kgpsp_interventions_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the KG PSP standard summary tables (register EX-003), by rule (docs/gold-coverage.md; rule in docs/sources/kgpsp_interventions.md "Gold by rule"): every published value of silver.kgpsp_interventions_counts, tables 1 (incidents by type and size) and 10 (deaths and injured by group), every year and every area as published, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block.

Evidence: warehouse/entity/gold_kgpsp_interventions_build.sql

## GP-362 entity gold_knf_banking_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the KNF monthly banking-sector data, by rule (docs/gold-coverage.md): every value of silver.knf_banking_series, every item of every sheet and bank group of the current workbook, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relations: silver the data files of silver.knf_banking_series (sheet × bank group × item path × period end) measure_key = knf_banking:knf_banking_series:<unit>:<sheet>:<item path>@<M|Q>: the sheet and Silver's item path (headings and parent labels joined with ' > ', identified by label, never by row position) are the measure; an item whose path changes between workbooks is a new series. The frequency is the block's own (Silver: Q when every date of the block is a quarter end, else M) and ends the key, so a measure_key has one frequency.

Evidence: warehouse/entity/gold_knf_banking_build.sql

## GP-363 entity gold_kowr_markets_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the KOWR weekly grain report (register PLS-033), table "Eksportowe ceny zbóż na rynkach zagranicznych (na bazie FOB)", by rule (docs/gold-coverage.md; rule in docs/sources/kowr_markets.md "Gold by rule"): every published price of silver.kowr_markets_fob_prices in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block.

Evidence: warehouse/entity/gold_kowr_markets_build.sql

## GP-364 entity gold_kowr_markets_build_eu `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the KOWR weekly grain report (register PLS-033), table "Ceny zakupu zbóż w krajach UE", by rule (docs/gold-coverage.md; rule in docs/sources/kowr_markets.md "Gold by rule"): every published weekly purchase price of silver.kowr_markets_eu_prices in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block.

Evidence: warehouse/entity/gold_kowr_markets_build_eu.sql

## GP-365 entity gold_kowr_markets_build_exchange `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the KOWR weekly grain report (register PLS-033), table "Ceny wybranych zbóż na krajowych giełdach towarowych", by rule (docs/gold-coverage.md; rule in docs/sources/kowr_markets.md "Gold by rule"): every published weekly offer price of silver.kowr_markets_exchange_offers in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relations: silver the data files of silver.kowr_markets_exchange_offers (commodity x week; minimum, maximum, average) block_id = kowr_markets_exchange_offers (the Silver table) measure_key = kowr_markets:kowr_markets_exchange_offers:PLN_T:<commodity>.<min|max|avg>@W: one measure per commodity x statistic as published (sale offers, not transaction prices); one frequency (W).

Evidence: warehouse/entity/gold_kowr_markets_build_exchange.sql

## GP-366 entity gold_measure_assignment `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Subject area, domain and additivity of each measure of ONE block (Gold redesign P4, #3665 choices 1, 5 and 6): the rules of gold.dim_indicator (models/gold/poc_dim_indicator.sql), applied to the rule-key measures of a per-block source. Kept as a table `assignment` before gold_measures.sql (warehouse/observations.py TABLES `prepare`) and run by the plan over the measures Gold holds, so a changed row of the lists rebuilds exactly the blocks whose measures it changes (the pairs digest in the block's recipe).

Evidence: warehouse/entity/gold_measure_assignment.sql

## GP-367 entity gold_measures `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold measures of ONE block (docs/gold-coverage.md): one row per measure of the block's build stage (`build`): the catalogue entry with its unit, frequency, size and period range. The indicator dimension's columns (Gold redesign P4, #3665 choice 5, one key formula with gold.dim_indicator): indicator_sk, source_sk and unit_sk are poc_sk of measure_key, source_system and the unit code (macros/poc_keys.sql), computed here, never joined; additivity, additivity_basis, domain_key and subject_area come from `assignment` (gold_measure_assignment.sql, prepared before this model). subject_area routes the measure's rows: to gold.fact_<subject_area>_<frequency>, or ('_U') to gold.<source>_observations (gold_observations.sql).

Evidence: warehouse/entity/gold_measures.sql

## GP-368 entity gold_mf_jst_budgets_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the Ministry of Finance local-government budget summaries, by rule (docs/gold-coverage.md): every value of silver.mf_jst_budget_summary, every item of the DW (revenue, expenditure, financing) and ZN (liabilities, receivables) summary workbooks of each unit type and quarter, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block.

Evidence: warehouse/entity/gold_mf_jst_budgets_build.sql

## GP-369 entity gold_mf_public_debt_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the Ministry of Finance public debt workbook, by rule (docs/gold-coverage.md): every value of silver.public_debt, every sheet, block and item of the workbook (public finance sector debt before and after consolidation by subsector, by instrument, by place of issue and residency, general government (EDP) debt by ESA 2010 instrument, the PDP-EDP bridge, debt in relation to GDP), in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. The workbook's figures are stocks at the end of a period (debt outstanding, a debt-to-GDP ratio at that date).

Evidence: warehouse/entity/gold_mf_public_debt_build.sql

## GP-370 entity gold_mf_state_budget_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the Ministry of Finance state budget execution reports, by rule (docs/gold-coverage.md): every value of silver.budget_execution, every line of table 1 ("Zestawienie ogólne z wykonania budżetu państwa") of the newest report of each year, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block.

Evidence: warehouse/entity/gold_mf_state_budget_build.sql

## GP-371 entity gold_mf_treasury_debt_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the Ministry of Finance State Treasury debt workbook, by rule (docs/gold-coverage.md): every value of silver.treasury_debt, every sheet, block and item of the workbook (debt by instrument, by holder, by currency, actual maturity, duration and average maturity, maturity of Treasury securities), in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. The rule is gold_mf_public_debt_build.sql's (the two workbooks share Silver's shape, macro xlsx_wide_series); the workbook's figures are stocks or averages at the end of a period.

Evidence: warehouse/entity/gold_mf_treasury_debt_build.sql

## GP-372 entity gold_nbp_bop_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of NBP's balance of payments and international investment position, by rule (docs/gold-coverage.md): every value of silver.nbp_bop_observations, the three workbooks (bop_m monthly, bop_q quarterly, iip_q end of quarter) in all three currencies (PLN, EUR, USD), in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relations: silver the data files of silver.nbp_bop_observations (workbook × currency sheet × item × period) measure_key = nbp_bop:nbp_bop_observations:mln_<currency>:<workbook>:<item code>@<M|Q>: workbook, currency and Silver's item code (fixed by rule from the English label and checked against the expected list by tests/nbp_bop_items.sql) are one measure; one frequency per workbook.

Evidence: warehouse/entity/gold_nbp_bop_build.sql

## GP-373 entity gold_nbp_bop_services_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of NBP's international trade in services by partner and item (register PLG-048), by rule (docs/gold-coverage.md): every value of silver.nbp_bop_services in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relations: silver the data files of silver.nbp_bop_services (flow × year × partner × EBOPS item, million PLN) measure_key = nbp_bop:nbp_bop_services:mln_pln:<flow>:<item code>@A: flow (credit = exports, debit = imports, net) and the EBOPS item code as published are one measure; one frequency (A). Items and their parent items (S and its components) are separate measures: a sum over measures double-counts. unit = million PLN, as published (mln_pln; D33) breakdown = {"partner": <partner name as published>}; 'World' is the total (is_total).

Evidence: warehouse/entity/gold_nbp_bop_services_build.sql

## GP-374 entity gold_nbp_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the NBP exchange rate tables, by rule (docs/gold-coverage.md): every rate of silver.nbp_fx_rates (tables A, B and C, every currency, every date), in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relation `silver`: the data files of silver.nbp_fx_rates (table × date × currency). measure_key = nbp:nbp_fx_rates:PLN:<table>:<mid|bid|ask>@D: the table and the kind of rate define the measure (A and B publish a mid rate, C a bid and an ask); the currency is the breakdown date_key = the table's effective date.

Evidence: warehouse/entity/gold_nbp_build.sql

## GP-375 entity gold_nbp_build_gold_fixings `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the NBP gold price, by rule (docs/gold-coverage.md): every fixing of silver.nbp_gold_fixings in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relation `silver`: the data files of silver.nbp_gold_fixings (one row per effective date). measure_key = nbp:nbp_gold_fixings:PLN/g:price@D; no breakdown; no territory (_Z) value = PLN per gram of gold of 1000 fineness, as published; a date without a price is no row

Evidence: warehouse/entity/gold_nbp_build_gold_fixings.sql

## GP-376 entity gold_nbp_monetary_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of NBP's monetary and MFI balance-sheet statistics (registers PLG-004, PLG-005), by rule (docs/gold-coverage.md; rule in docs/sources/nbp_monetary.md "Gold by rule"): every published value of silver.nbp_monetary_series, every item of every table of the eight workbooks, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relations: silver the data files of silver.nbp_monetary_series (workbook × sheet × table × item code × item label × month) measure_key = nbp_monetary:nbp_monetary_series:<unit>:<workbook>:<sheet>:<table_no>:<item code>[:<item label>]@M: workbook, sheet, table and the column number NBP prints above the data (item_code, never the column position) are the measure.

Evidence: warehouse/entity/gold_nbp_monetary_build.sql

## GP-377 entity gold_nfz_services_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the NFZ statistics API, services (JGP), by rule (docs/gold-coverage.md; rule in docs/sources/nfz_services.md "Gold by rule"): every published value of the basic-data table ("Dane ogólne") of every benefit, for Poland and the 16 NFZ regional branches, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the files of silver.nfz_services_basic_data as one block.

Evidence: warehouse/entity/gold_nfz_services_build.sql

## GP-378 entity gold_nfz_waiting_times_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the NFZ waiting times (API Terminy Leczenia v1.4, register PLS-015), by rule (docs/gold-coverage.md; rule in docs/sources/nfz_waiting_times.md "Gold by rule"): every published statistic of every queue entry of silver.nfz_waiting_times_queues (the newest complete monthly snapshot) in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block.

Evidence: warehouse/entity/gold_nfz_waiting_times_build.sql

## GP-379 entity gold_observations `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold fact rows of ONE block (docs/gold-coverage.md; Gold redesign P4, #3665 choices 3 and 4): every row of the block's build stage (`build`: the 21-column common observation shape), one per series × period, with the columns of a subject fact gold.fact_<subject_area>_<frequency> and the table each row goes to (`fact_table`, not written). warehouse/observations.py checks the grain here (series_key × date_key unique; a rule key ends `@<frequency>`, so it never meets a curated hand key in a fact) and then writes one file per table, each sorted by breakdown_sk, measure_key, geography_key, series_key, date_key (the key columns run-length encode). series_key as in the macro poc_series_key: measure | area (an unmatched area keeps its code) | breakdown.

Evidence: warehouse/entity/gold_observations.sql

## GP-380 entity gold_oecd_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the OECD Data Explorer selection, by rule (docs/gold-coverage.md): every row of silver.oecd_cli (dataflow DSD_STES@DF_CLI) with a value, every measure and every area, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relations: silver the data files of silver.oecd_cli (series × period) geo_map gold.map_geography rows of OECD (source_code, geography_key) measure_key = oecd:oecd_cli:<UNIT_MEASURE>:<MEASURE>:<ADJUSTMENT>:<TRANSFORMATION>:<METHODOLOGY>@<FREQ>: every dimension of the dataflow other than the area and the frequency defines the measure (an amplitude-adjusted index and its growth rate are not one measure broken down), so no series has a breakdown. The frequency ends the key because series_key has none.

Evidence: warehouse/entity/gold_oecd_build.sql

## GP-381 entity gold_owid_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the Our World in Data charts (register CD-031), by rule (docs/gold-coverage.md): every row of silver.owid_observations with a value, the three selected charts and every OWID entity (countries, OWID's own areas, regions, income groups and historical states), in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block.

Evidence: warehouse/entity/gold_owid_build.sql

## GP-382 entity gold_pkw_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of PKW election results (register PLG-029), by rule (docs/gold-coverage.md; rule in docs/sources/pkw.md "Gold by rule"): every published value of silver.pkw_results, every election, level, area, protocol column, committee list and candidate of the declared result files, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relations: silver the data files of silver.pkw_results (one published cell: election x level x file x area x column) geo_map gold.map_geography rows of pkw (static TERYT rows of macros/sources/pkw.sql, never Silver) block_id = pkw_results (the Silver table) measure_key = pkw:pkw_results:<unit>:<election type>:<measure>@D.

Evidence: warehouse/entity/gold_pkw_build.sql

## GP-383 entity gold_series `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold series of ONE block (docs/gold-coverage.md): one row per time series of the block's build stage (`build`), with the columns of gold.dim_series plus the block's version. The breakdown is the key breakdown_sk of the block's combination dimension (`combinations`: gold_breakdown_combinations.sql, written as gold.<source>_breakdown; Gold redesign P3, #3649), joined by the series' dataset (the marked expression, put in place by warehouse/observations.py: the block, or the finer part of it the source declares) and breakdown text; a series whose rows fall in two datasets repeats its series_key and the block is rejected. series_key still holds the build stage's breakdown text, so no series_key changes.

Evidence: warehouse/entity/gold_series.sql

## GP-384 entity gold_un_wpp_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the UN World Population Prospects 2024, demographic indicators (medium variant), by rule (docs/gold-coverage.md): every estimate of silver.un_wpp_demographic_indicators, all 54 indicators and every location (countries, areas and the UN's groups), in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block.

Evidence: warehouse/entity/gold_un_wpp_build.sql

## GP-385 entity gold_unctad_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the UNCTAD Data Hub tables, by rule (docs/gold-coverage.md): every measure of every row of the nine Silver tables with a value, every economy and dimension, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to each table's files as one block; the nine tables share one shape (macros/unctad.sql unctad_table), so they share this stage. Relations: silver the data files of ONE Silver table (period × economy × dimensions; the measures are a JSON map of value, footnote and missing-value reason by measure name) geo_map gold.map_geography rows of UNCTAD (UNCTAD economy code → area: the EU27 members, 3412 European Union (2020 …) = EU27_2020, 0000 World) block_id = the Silver table (silver.entity is the Data Hub report code, e.g.

Evidence: warehouse/entity/gold_unctad_build.sql

## GP-386 entity gold_undata_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the UN Statistical Yearbook tables (UNdata), by rule (docs/gold-coverage.md): every row of silver.undata_syb_values with a value, every table, series and area, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relations: silver the data files of silver.undata_syb_values (table × area × year × series, newest edition) geo_map the result of gold_undata_map.sql: UN M49 codes → countries, World and the EU27 members measure_key = undata:undata_syb_values:<unit>:<table>:<series>@A: the Yearbook names a series by its text, which carries the unit in its last brackets ("GDP in current prices (millions of US dollars)"); the series text is the measure code as published ('|' would split the series key and becomes '/'). No breakdowns: a Yearbook series is one measure.

Evidence: warehouse/entity/gold_undata_build.sql

## GP-387 entity gold_undata_map `observed`
- Given a Silver block of the source
- When the block writer runs
- Then UNdata geography map for the per-block Gold build (docs/gold-coverage.md): UN M49 code (as Silver holds it, without leading zeros) -> geography_key, one row per code. Run once per run by warehouse/observations.py over the source's lookups; the build stage and the builder's check of a changed map both read this result. Relations: geo_map gold.map_geography rows of UNdata (the EU27 members and 1 = World; the curated map) areas gold.dim_geography (geography_key, iso3, level_name) For a country, M49 is the ISO 3166-1 numeric code (the UN Statistics Division assigns both), so a country code is mapped through its ISO 3166-1 alpha-3 code to the country Gold has under that code; the correspondence is ISO 3166-1 (numeric -> alpha-3, all 249 entries, the view iso3166_numeric of gold_iso3166_numeric.sql). The rows of the curated map win where both have a code.

Evidence: warehouse/entity/gold_undata_map.sql

## GP-388 entity gold_undp_hdr_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the UNDP Human Development Report time series, by rule (docs/gold-coverage.md): every row of silver.undp_hdr_indices with a value, every indicator and every country or aggregate, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relations: silver the data files of silver.undp_hdr_indices (area × indicator × year, newest report) geo_map gold.map_geography rows of UNDP HDR (ISO 3166 alpha-3 → country, ZZK.WORLD → WB:WLD) measure_key = undp_hdr:undp_hdr_indices:_Z:<indicator>@A: an indicator (the file's column name without the year) is one measure whole, as WDI's codes are: hdi_f and le_m are the HDR's own indicators for a sex, gii_rank its own rank, so no series has a breakdown.

Evidence: warehouse/entity/gold_undp_hdr_build.sql

## GP-389 entity gold_unece_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the UNECE Statistical Database tables, by rule (docs/gold-coverage.md): every row of silver.unece_observations with a value, every table, series and area, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relations: silver the data files of silver.unece_observations (table × series × period) geo_map gold.map_geography rows of UNECE (UN M49 country codes, E27, EAA) measure_key = unece:unece_observations:_Z:<table id>[:<codes>]@<freq>: the value codes of every variable of the table other than the area, joined by '.' in the table's variable order (indicator, measurement, price base, adjustment: PXWeb tables carry only measure variables and the area), so no series has a breakdown. The table id is the table as landed without its part suffix.

Evidence: warehouse/entity/gold_unece_build.sql

## GP-390 entity gold_unesco_uis_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the UNESCO UIS Data API selections, by rule (docs/gold-coverage.md): every row of silver.unesco_uis_observations with a value, both selections and every geographic unit the UIS publishes them for, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block.

Evidence: warehouse/entity/gold_unesco_uis_build.sql

## GP-391 entity gold_who_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the WHO data.who.int indicator files, by rule (docs/gold-coverage.md): every row of silver.who_observations with a value, both indicators and every area WHO publishes them for, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block.

Evidence: warehouse/entity/gold_who_build.sql

## GP-392 entity gold_who_map `observed`
- Given a Silver block of the source
- When the block writer runs
- Then WHO data.who.int geography map for the per-block Gold build (docs/gold-coverage.md): source code `<area type>:<UN M49 code>` (as Silver holds the code, without leading zeros) -> geography_key, one row per code. Run once per run by warehouse/observations.py over the source's lookups; the build stage and the builder's check of a changed map both read this result.

Evidence: warehouse/entity/gold_who_map.sql

## GP-393 entity gold_wikimedia_pageviews_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the Wikimedia pageviews (register CD-025, topics layer O32), by rule (docs/gold-coverage.md): every article × day of silver.wiki_article_views in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. The curated fact_* tables take no attention signal, so this source has no poc_build stage and no KPI (docs/sources/ wikimedia_pageviews.md "Gold by rule"). Relation `silver`: the data files of silver.wiki_article_views.

Evidence: warehouse/entity/gold_wikimedia_pageviews_build.sql

## GP-394 entity gold_wipo_ip_stats_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of WIPO IP Statistics (register GL-032), by rule (docs/gold-coverage.md; rule in docs/sources/wipo_ip_stats.md "Gold by rule"): every published count of the three Silver tables silver.wipo_ip_stats_patent_publications, silver.wipo_ip_stats_patent_grants and silver.wipo_ip_stats_designs, every filing office, applicant origin, WIPO technology field or Locarno class and year, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to each table's files as one block; the tables share this stage. Relations: silver the data files of ONE of the three Silver tables (patents: office x origin x technology field x year; designs: measure x office x origin x Locarno class x year).

Evidence: warehouse/entity/gold_wipo_ip_stats_build.sql

## GP-395 entity gold_world_bank_edstats_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the World Bank Education Statistics (OECD PISA mean scores, API source 12), by rule (docs/gold-coverage.md): every row of silver.edstats_pisa with a value, every subject, economy and assessment year, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block.

Evidence: warehouse/entity/gold_world_bank_edstats_build.sql

## GP-396 entity gold_world_bank_es_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the World Bank Enterprise Surveys (register GL-010, Data360 dataset WB_ES), by rule (docs/gold-coverage.md; rule in docs/sources/world_bank_es.md "Gold by rule"): every published value of silver.world_bank_es_observations, every indicator (WB_ES_T_* all firms, WB_ES_M_* manufacturing, WB_ES_S_* services), economy, survey year and breakdown, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block.

Evidence: warehouse/entity/gold_world_bank_es_build.sql

## GP-397 entity gold_world_bank_findex_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the World Bank Global Findex Database, by rule (docs/gold-coverage.md): every row of silver.findex_observations with a value, every indicator, economy, survey year and population group, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relations: silver the data files of silver.findex_observations (economy × survey year × group × indicator, newest edition) geo_map gold.map_geography rows of Findex (World Bank economy codes: ISO3 countries, WB regions and income groups, as WDI) measure_key = world_bank_findex:findex_observations:_Z:<indicator>@A: an indicator code is one measure whole (account_t_d, borrow_any_t_d …). The unit is not in the key: Findex states it nowhere per row.

Evidence: warehouse/entity/gold_world_bank_findex_build.sql

## GP-398 entity gold_world_bank_gem_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the World Bank Global Economic Monitor (API source 15), by rule (docs/gold-coverage.md): every row of silver.gem_observations with a value, every declared series, economy and frequency GEM publishes it at, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block.

Evidence: warehouse/entity/gold_world_bank_gem_build.sql

## GP-399 entity gold_world_bank_icp_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the World Bank International Comparison Program (ICP 2021, API source 90), by rule (docs/gold-coverage.md): every row of silver.icp_observations with a value, every expenditure category, classification, economy and benchmark group, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block.

Evidence: warehouse/entity/gold_world_bank_icp_build.sql

## GP-400 entity gold_world_bank_ids_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the World Bank International Debt Statistics, by rule (docs/gold-coverage.md): every row of silver.ids_observations with a value, every series, debtor economy and counterpart area, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relations: silver the data files of silver.ids_observations (debtor × counterpart × series × year, newest archive) geo_map gold.map_geography rows of World Bank IDS (World Bank economy codes: ISO3 countries, WB groups) measure_key = world_bank_ids:ids_observations:_Z:<series code>@A: a series code is one measure whole, as for WDI. The unit is not in the key (`_Z`): IDS states it in the series name only.

Evidence: warehouse/entity/gold_world_bank_ids_build.sql

## GP-401 entity gold_world_bank_wdi_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of World Bank WDI, by rule (docs/gold-coverage.md): every row of silver.wdi_observations with a value, every indicator and every economy, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relations: silver the data files of silver.wdi_observations (economy × indicator × year) geo_map gold.map_geography rows of WDI (source_code, geography_key) indicators silver.wdi_indicators (name, unit of measure) measure_key = world_bank_wdi:wdi_observations:_Z:<indicator code>@A. The unit is not part of the key: WDI states it in the indicator's name and in a metadata field that is filled or corrected without the indicator changing, and a key must not change with it.

Evidence: warehouse/entity/gold_world_bank_wdi_build.sql

## GP-402 entity gold_world_bank_wgi_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of the World Bank Worldwide Governance Indicators, by rule (docs/gold-coverage.md): every row of silver.wgi_observations with a value, every indicator and economy, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relations: silver the data files of silver.wgi_observations (economy × indicator × year, newest archive) geo_map gold.map_geography rows of WGI (World Bank economy codes as WDI) indicators silver.wgi_indicators (name, unit of measure) measure_key = world_bank_wgi:wgi_observations:_Z:<indicator code>@A: an indicator code is one measure whole (GOV_WGI_<dimension>.<EST|SC|SC_LB|SC_UB|SE|SR>: the estimate, the 0-100 score with its 90 % bounds, the standard error and the number of sources of six governance dimensions), as for WDI.

Evidence: warehouse/entity/gold_world_bank_wgi_build.sql

## GP-403 entity gold_wto_stats_build `observed`
- Given a Silver block of the source
- When the block writer runs
- Then Gold build stage of WTO Stats, OECD-WTO BaTIS BPM6 (register GL-020), by rule (docs/gold-coverage.md; rule in docs/sources/wto_stats.md "Gold by rule"): every published value of silver.wto_stats_services_trade, every reporter, partner, flow, EBOPS 2010 item and year Bronze keeps (Poland as reporter or partner, the group reporters), each of the three published values, in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block.

Evidence: warehouse/entity/gold_wto_stats_build.sql

## GP-404 Gold registration of arimr_payments `observed`
- Given Silver of arimr_payments
- When shared Gold models build
- Then arimr_payments (register PLS-034): Gold registration, decision D34 (docs/source-registration.md). Block 'direct_payments' (models/gold_stage/poc_build_arimr_payments.sql); areas by name as printed (lower case, spaced hyphens closed), matched to the TERYT voivodeship names of dim_geography, 'polska' (the reports' "Razem") = Poland.

Evidence: warehouse/macros/sources/arimr_payments.sql

## GP-405 Gold registration of barometr_zawodow `observed`
- Given Silver of barometr_zawodow
- When shared Gold models build
- Then barometr_zawodow (register PLS-030, #454): Gold registration, decision D34 (docs/source-registration.md). Block 'forecast' (models/gold_stage/poc_build_barometr_zawodow.sql). The posters name voivodeships, not codes ("województwo małopolskie", in 2022 without diacritics: "województwo slaskie"): Silver maps the printed name, lower case, diacritics and every non-letter removed, to its TERC code through the static list below (complete; the Silver test tests/barometr_zawodow_forecasts_complete.sql fails when a name is not in it or an edition misses an area), so the geography map reads codes, never names.

Evidence: warehouse/macros/sources/barometr_zawodow.sql

## GP-406 Gold registration of bis `observed`
- Given Silver of bis
- When shared Gold models build
- Then BIS Data Portal (gold.build_bis, #2861): D34 registration (docs/source-registration.md).

Evidence: warehouse/macros/sources/bis.sql

## GP-407 Gold registration of cckp_era5 `observed`
- Given Silver of cckp_era5
- When shared Gold models build
- Then cckp_era5 (register GL-036, #2421): Gold registration, decision D34 (docs/source-registration.md). Block 'era5' (models/gold_stage/poc_build_cckp_era5.sql).

Evidence: warehouse/macros/sources/cckp_era5.sql

## GP-408 Gold registration of ceidg `observed`
- Given Silver of ceidg
- When shared Gold models build
- Then ceidg (register PLG-014, #3049): Gold registration, decision D34 (docs/source-registration.md). Block 'entries' (models/gold_stage/poc_build_ceidg.sql).

Evidence: warehouse/macros/sources/ceidg.sql

## GP-409 Gold registration of cepik `observed`
- Given Silver of cepik
- When shared Gold models build
- Then cepik (register PL-ENV-024): Gold registration, decision D34 (docs/source-registration.md). Block 'vehicle_registrations' (models/gold_stage/poc_build_cepik.sql); areas by voivodeship name as printed (lower case), matched to the TERYT voivodeship names of dim_geography, 'polska' = Poland. A static list from geo, so the map never waits for the source's Silver table (no optional input needed).

Evidence: warehouse/macros/sources/cepik.sql

## GP-410 Gold registration of cez_ari `observed`
- Given Silver of cez_ari
- When shared Gold models build
- Then cez_ari (register PLS-039; #3479): geography codes (D34 registration, docs/source-registration.md). The source has no curated Gold block: its weekly rows go to Gold by rule through gold.observations (warehouse/entity/gold_cez_ari_build.sql, D35 (4)), which reads this map as lookup geo_map. Geography from geo only (the map never waits for the source's Silver table): the 4-digit TERYT powiat code (Silver pads the file's 3-digit codes) -> its powiat; a code no longer in TERYT stays unmatched (_X).

Evidence: warehouse/macros/sources/cez_ari.sql

## GP-411 Gold registration of cez_care_reports `observed`
- Given Silver of cez_care_reports
- When shared Gold models build
- Then cez_care_reports (register PLS-040; #3516): Gold registration, decision D34 (docs/source-registration.md). Two blocks of models/gold_stage/poc_build_cez_care_reports.sql: mz06 (school-nurse tables) and mz11 (outpatient-care tables). Geography from geo only (the map never waits for the source's Silver table): the 4-digit TERYT powiat code → its powiat (a code no longer in TERYT stays unmatched, _X), the voivodeship name in capitals as published → its voivodeship (TERYT names, upper-cased), PL → Poland.

Evidence: warehouse/macros/sources/cez_care_reports.sql

## GP-412 Gold registration of cez_open_data `observed`
- Given Silver of cez_open_data
- When shared Gold models build
- Then cez_open_data (registers PLS-036, PLS-037, PLS-038; #3436, #3437, #3478): Gold registration, decision D34 (docs/source-registration.md). Three blocks of models/gold_stage/poc_build_cez_open_data.sql: vaccinations (PLS-036), prescriptions (PLS-037) and covid (PLS-038). Geography from geo only (the map never waits for the source's Silver tables): the 4-digit TERYT powiat code → its powiat (a code no longer in TERYT stays unmatched, _X), the voivodeship name in capitals as published → its voivodeship (TERYT names, upper-cased), the 2-digit TERYT voivodeship code → its voivodeship, g + the first six digits of a TERYT gmina code → its gmina (types 1, 2, 3: one per six-digit code; the type digit changed for gminas that became urban-rural after the 2022 file, so the build stage joins a 7-digit code by its first six), PL → Poland.

Evidence: warehouse/macros/sources/cez_open_data.sql

## GP-413 Gold registration of cez_registers `observed`
- Given Silver of cez_registers
- When shared Gold models build
- Then cez_registers (registers PLS-041, PLS-042, PLS-043): Silver helpers, Gold registration (D34, docs/source-registration.md) and geography. The exports store an empty field as an empty string; it is a missing value, never zero.

Evidence: warehouse/macros/sources/cez_registers.sql

## GP-414 Gold registration of cie_sio `observed`
- Given Silver of cie_sio
- When shared Gold models build
- Then cie_sio (register PLS-022, SIO archival education statistics of cie.gov.pl): Gold registration, decision D34 (docs/source-registration.md), and the voivodeship list the Silver models use. Blocks 'teachers', 'schools', 'graduates' (models/gold_stage/poc_build_cie_sio.sql). Areas: the two-digit GUS voivodeship id ("Id WojGUS") the workbooks print, 'PL' for the Poland rows; mapped to dim_geography's TERYT voivodeships ('TERC:<id>').

Evidence: warehouse/macros/sources/cie_sio.sql

## GP-415 Gold registration of companies_house `observed`
- Given Silver of companies_house
- When shared Gold models build
- Then UK Companies House Free Company Data Product (gold.build_companies_house, #1502): D34 registration (docs/source-registration.md). No geography macro: the build stage sets GB itself (the source has no area codes; the country of origin is a breakdown).

Evidence: warehouse/macros/sources/companies_house.sql

## GP-416 Gold registration of crossref `observed`
- Given Silver of crossref
- When shared Gold models build
- Then crossref (register CD-029): Gold registration, decision D34 (docs/source-registration.md). Block 'works_pl' (models/gold_stage/poc_build_crossref.sql): works with affiliation text naming Poland or Polska (lower bound; can match foreign addresses); the area is Poland by the selection rule (source code 'PL'). The block name repeats the one in poc_build_crossref.sql.

Evidence: warehouse/macros/sources/crossref.sql

## GP-417 Gold registration of dane_gov_pl `observed`
- Given Silver of dane_gov_pl
- When shared Gold models build
- Then dane.gov.pl open-data catalogue via data.europa.eu (register PLG-030, #3263): Gold block catalogue (models/gold_stage/poc_build_dane_gov_pl.sql). D34 registration (docs/source-registration.md).

Evidence: warehouse/macros/sources/dane_gov_pl.sql

## GP-418 Gold registration of ecb `observed`
- Given Silver of ecb
- When shared Gold models build
- Then ECB geography codes (D34 registration, docs/source-registration.md).

Evidence: warehouse/macros/sources/ecb.sql

## GP-419 Gold registration of eea `observed`
- Given Silver of eea
- When shared Gold models build
- Then EEA geography codes (D34 registration, docs/source-registration.md).

Evidence: warehouse/macros/sources/eea.sql

## GP-420 Gold registration of eli_pl `observed`
- Given Silver of eli_pl
- When shared Gold models build
- Then ELI Poland (register PLG-026, #483): Gold block acts (models/gold_stage/poc_build_eli_pl.sql). D34 registration (docs/source-registration.md).

Evidence: warehouse/macros/sources/eli_pl.sql

## GP-421 Gold registration of entsog `observed`
- Given Silver of entsog
- When shared Gold models build
- Then entsog (register PL-ENV-021): Gold registration, decision D34 (docs/source-registration.md). One block 'physical_flow' (models/gold_stage/poc_build_entsog.sql): GAZ-SYSTEM daily physical flows by point group and the totals, Poland (operator PL-TSO-0002 → PL).

Evidence: warehouse/macros/sources/entsog.sql

## GP-422 Gold registration of epo_statistics `observed`
- Given Silver of epo_statistics
- When shared Gold models build
- Then epo_statistics (register EX-004): Gold registration, decision D34 (docs/source-registration.md). Four blocks (models/gold_stage/poc_build_epo_statistics.sql): the country tables, the field tables (all origins), the field x country tables and Poland's NUTS 2 regions.

Evidence: warehouse/macros/sources/epo_statistics.sql

## GP-423 Gold registration of eurostat `observed`
- Given Silver of eurostat
- When shared Gold models build
- Then Eurostat geography codes (decision D34, docs/source-registration.md): the codes of Eurostat's GEO code list, mapped by code. The curated Gold block of Eurostat (poc_build_eurostat) and its lists are at the end of this file; the per-block full coverage (warehouse/observations.py, D35) reads this map through gold.map_geography. Mapped: EL and UK to their ISO codes; every Polish NUTS code through seed nuts_pl (D47, by code: the current NUTS 1 and NUTS 2 regions as poc_nuts_pl(), the 73 current NUTS 3 codes to their podregion `BDL:<id>`, and every older Polish code Eurostat used to its own area `NUTS:<code>`, which dim_geography builds from the same seed); countries; NUTS regions of other countries; Eurostat aggregates (a code of NUTS shape whose first two characters are not a NUTS country, such as EA19, EU15 or EFTA, is an aggregate; #2775).

Evidence: warehouse/macros/sources/eurostat.sql

## GP-424 Gold registration of faostat `observed`
- Given Silver of faostat
- When shared Gold models build
- Then FAOSTAT geography codes (D34 registration, docs/source-registration.md). Reads the source's own Silver data through poc_optional_ref, so models/gold_stage/poc_map_geography.sql lists those models in its config meta `optional_parents` (ops/repo_check.py pairs the two).

Evidence: warehouse/macros/sources/faostat.sql

## GP-425 Gold registration of gddkia_gpr `observed`
- Given Silver of gddkia_gpr
- When shared Gold models build
- Then gddkia_gpr (register PL-ENV-022): Gold registration, decision D34 (docs/source-registration.md). Block 'sdrr' (models/gold_stage/poc_build_gddkia_gpr.sql). Areas: the files' "Nr woj." is the two-digit TERYT voivodeship code (lpad in silver.gddkia_gpr_sdrr), matched to dim_geography's terc_code; 'PL' = Poland. A static list from geo, so the shared map reads no Silver table of this source (no poc_optional_ref needed).

Evidence: warehouse/macros/sources/gddkia_gpr.sql

## GP-426 Gold registration of gddkia_mop `observed`
- Given Silver of gddkia_mop
- When shared Gold models build
- Then gddkia_mop (register PL-ENV-023): Gold registration, decision D34 (docs/source-registration.md). Block 'rest_areas' (models/gold_stage/poc_build_gddkia_mop.sql): rest areas of the monthly MOP table by voivodeship and current category. Areas: the voivodeship name as printed (lower case, silver.gddkia_mop_rest_areas voivodeship_name) matched to the TERYT voivodeship names of dim_geography, 'PL' = Poland. A static list from geo, so the map never waits for this source's Silver table (no poc_optional_ref needed).

Evidence: warehouse/macros/sources/gddkia_mop.sql

## GP-427 Gold registration of gios_air_quality `observed`
- Given Silver of gios_air_quality
- When shared Gold models build
- Then gios_air_quality (register PL-ENV-010): Gold registration, decision D34 (docs/source-registration.md). Block 'air_daily' (models/gold_stage/poc_build_gios_air_quality.sql): daily means of five pollutants for Poland and the voivodeships (provisional API values); blocks 'air_verified_daily' and 'air_verified_monthly' (#3119): the verified values of the yearly archive (models/gold_stage/poc_gios_air_verified.sql). Areas: the station's voivodeship as the API and the archive's station workbook print it (upper case), mapped by a static list to the two-digit TERC code of dim_geography, and 'POLSKA' = Poland. A name outside the list maps to _X (build_check rows_geography_unmatched) and fails the accepted_values test of silver.gios_air_stations first.

Evidence: warehouse/macros/sources/gios_air_quality.sql

## GP-428 Gold registration of gios_groundwater `observed`
- Given Silver of gios_groundwater
- When shared Gold models build
- Then GIOŚ groundwater quality monitoring (register PL-ENV-012, #2870): Gold registration, decision D34 (docs/source-registration.md). Block 'nitrate' (models/gold_stage/poc_build_gios_groundwater.sql): monitoring points with nitrate results and those above 50 mg/l NO3, per year and monitoring kind, Poland and voivodeships.

Evidence: warehouse/macros/sources/gios_groundwater.sql

## GP-429 Gold registration of gios_surface_water `observed`
- Given Silver of gios_surface_water
- When shared Gold models build
- Then GIOŚ surface-water status assessment 2019-2024 (register PL-ENV-011, #3312): Gold registration, decision D34 (docs/source-registration.md). Block 'status' (models/gold_stage/poc_build_gios_surface_water.sql): surface water bodies by status class per water category and assessment, Poland.

Evidence: warehouse/macros/sources/gios_surface_water.sql

## GP-430 Gold registration of gis_sanitary `observed`
- Given Silver of gis_sanitary
- When shared Gold models build
- Then gis_sanitary (register PLS-018, #442): Gold registration, decision D34 (docs/source-registration.md). Block 'food_samples' (models/gold_stage/poc_build_gis_sanitary.sql). The table is national: one static code, PL.

Evidence: warehouse/macros/sources/gis_sanitary.sql

## GP-431 Gold registration of gleif `observed`
- Given Silver of gleif
- When shared Gold models build
- Then GLEIF geography codes (D34 registration, docs/source-registration.md).

Evidence: warehouse/macros/sources/gleif.sql

## GP-432 Gold registration of gpw_ebi `observed`
- Given Silver of gpw_ebi
- When shared Gold models build
- Then GPW EBI issuer reports (gold.build_gpw_ebi, #1488): one block; Poland only (NewConnect and Catalyst issuers' reports on GPW's list), so no geography macro (the build stage writes PL). D34 registration (docs/source-registration.md).

Evidence: warehouse/macros/sources/gpw_ebi.sql

## GP-433 Gold registration of gtfs_gdansk `observed`
- Given Silver of gtfs_gdansk
- When shared Gold models build
- Then gtfs_gdansk (register PL-ENV-029): Gold registration (D34, docs/source-registration.md), and the Silver and Gold SQL shared by the city GTFS family (gtfs_gdansk, gtfs_poznan, gtfs_krakow, gtfs_wroclaw; ingestion/common/gtfs.py). The shared macros live here because a per-source macro file counts only for the models that call it (warehouse/changed.py); a file under macros/ outside sources/ would rebuild every model of the project.

Evidence: warehouse/macros/sources/gtfs_gdansk.sql

## GP-434 Gold registration of gtfs_krakow `observed`
- Given Silver of gtfs_krakow
- When shared Gold models build
- Then gtfs_krakow (register PL-ENV-031): Gold registration (D34, docs/source-registration.md). The SQL of the build stage and of the Silver and entity models is shared by the city GTFS family (warehouse/macros/sources/gtfs_gdansk.sql).

Evidence: warehouse/macros/sources/gtfs_krakow.sql

## GP-435 Gold registration of gtfs_poznan `observed`
- Given Silver of gtfs_poznan
- When shared Gold models build
- Then gtfs_poznan (register PL-ENV-030): Gold registration (D34, docs/source-registration.md). The SQL of the build stage and of the Silver and entity models is shared by the city GTFS family (warehouse/macros/sources/gtfs_gdansk.sql).

Evidence: warehouse/macros/sources/gtfs_poznan.sql

## GP-436 Gold registration of gtfs_wroclaw `observed`
- Given Silver of gtfs_wroclaw
- When shared Gold models build
- Then gtfs_wroclaw (register PL-ENV-032): Gold registration (D34, docs/source-registration.md). The SQL of the build stage and of the Silver and entity models is shared by the city GTFS family (warehouse/macros/sources/gtfs_gdansk.sql).

Evidence: warehouse/macros/sources/gtfs_wroclaw.sql

## GP-437 Gold registration of gugik_bdot10k `observed`
- Given Silver of gugik_bdot10k
- When shared Gold models build
- Then gugik_bdot10k (register PL-ENV-003): Gold registration, decision D34 (docs/source-registration.md). Block 'powiat_packages' (models/gold_stage/poc_build_gugik_bdot10k.sql); areas by the first two digits of the powiat TERYT code the package index gives (voivodeship TERC), matched to the TERC keys of dim_geography, 'PL' = Poland. Static: read from geo only, so the map never waits for this source.

Evidence: warehouse/macros/sources/gugik_bdot10k.sql

## GP-438 Gold registration of gugik_egib `observed`
- Given Silver of gugik_egib
- When shared Gold models build
- Then gugik_egib (register PL-ENV-006): Gold registration, decision D34 (docs/source-registration.md). Blocks 'parcels' and 'buildings' (models/gold_stage/poc_build_gugik_egib.sql): register counts of the KI EGiB aggregate WFS per powiat, voivodeship and Poland at each snapshot date. Source codes: 'PL', the voivodeship's 2-digit and the powiat's 4-digit TERYT code (the filter of the request), mapped by code to dim_geography.

Evidence: warehouse/macros/sources/gugik_egib.sql

## GP-439 Gold registration of gugik_nmt `observed`
- Given Silver of gugik_nmt
- When shared Gold models build
- Then gugik_nmt (register PL-ENV-005): Gold registration, decision D34 (docs/source-registration.md). Block 'sheets' (A, Poland and voivodeships) of models/gold_stage/poc_build_gugik_nmt.sql, elevation sheet editions by service and data year. Area codes of the build stage: 'PL' for Poland and the 2-digit TERYT voivodeship code of the PRG boundary that contains the sheet's footprint centroid (silver.prg_units, teryt_code), mapped here to the TERYT voivodeships of dim_geography (static: reads only `geo`).

Evidence: warehouse/macros/sources/gugik_nmt.sql

## GP-440 Gold registration of gugik_orto `observed`
- Given Silver of gugik_orto
- When shared Gold models build
- Then gugik_orto (register PL-ENV-004): Gold registration, decision D34 (docs/source-registration.md). Block 'sheets' (A, Poland and voivodeships) of models/gold_stage/poc_build_gugik_orto.sql, orthophoto sheet editions by data year. Area codes of the build stage: 'PL' for Poland and the 2-digit TERYT voivodeship code of the PRG boundary that contains the sheet's footprint centroid (silver.prg_units, teryt_code), mapped here to the TERYT voivodeships of dim_geography (static: reads only `geo`).

Evidence: warehouse/macros/sources/gugik_orto.sql

## GP-441 Gold registration of gugik_prg `observed`
- Given Silver of gugik_prg
- When shared Gold models build
- Then gugik_prg (registers PL-ENV-001 boundaries, PL-ENV-007 address points): Gold registration, decision D34 (docs/source-registration.md). Moved here from the lists of poc_blocks.sql when the second block was added (#3106). Block 'jednostki_administracyjne': the area of every administrative unit (silver.prg_units); block 'punkty_adresowe': the number of address points per gmina, powiat, voivodeship and Poland (models/gold_stage/poc_prg_address_counts.sql). One build stage, models/gold_stage/poc_build_prg.sql.

Evidence: warehouse/macros/sources/gugik_prg.sql

## GP-442 Gold registration of gugik_prng `observed`
- Given Silver of gugik_prng
- When shared Gold models build
- Then gugik_prng (register PL-ENV-002): Gold registration, decision D34 (docs/source-registration.md). Blocks 'miejscowosci' and 'obiekty_fizjograficzne' (models/gold_stage/poc_build_gugik_prng.sql); areas by TERYT code as the register publishes them for gminas (7 digits) and their powiats (4) and voivodeships (2), matched to the TERC keys of dim_geography, 'PL' = Poland. Static: read from geo only, so the map never waits for this source.

Evidence: warehouse/macros/sources/gugik_prng.sql

## GP-443 Gold registration of gunb_rwdz `observed`
- Given Silver of gunb_rwdz
- When shared Gold models build
- Then gunb_rwdz (register PL-ENV-033): Gold registration, decision D34 (docs/source-registration.md). Block 'permits' (models/gold_stage/poc_build_gunb_rwdz.sql): building-permit decisions per month of the GUNB register (RWDZ). Areas are 'PL' for Poland, the 2-digit TERC code of the voivodeship of the file and the 4-digit TERC code of the powiat of the record's TERYT code, matched to the TERYT units of dim_geography (a static rule, no Silver table read).

Evidence: warehouse/macros/sources/gunb_rwdz.sql

## GP-444 Gold registration of gus_bdl `observed`
- Given Silver of gus_bdl
- When shared Gold models build
- Then GUS BDL geography codes (D34 registration, docs/source-registration.md): the API's unit ids (gus_bdl_api) and the web export's TERYT codes (gus_bdl_terc).

Evidence: warehouse/macros/sources/gus_bdl.sql

## GP-445 Gold registration of gus_culture `observed`
- Given Silver of gus_culture
- When shared Gold models build
- Then gus_culture (register PLS-027): Gold registration, decision D34 (docs/source-registration.md). Block 'culture_institutions' (models/gold_stage/poc_build_gus_culture.sql); areas by name as printed (lower case), matched to the TERYT voivodeship names of dim_geography, 'polska' = Poland.

Evidence: warehouse/macros/sources/gus_culture.sql

## GP-446 Gold registration of gus_culture_participation `observed`
- Given Silver of gus_culture_participation
- When shared Gold models build
- Then gus_culture_participation (register PLS-028): Gold registration, decision D34 (docs/source-registration.md). Block 'participation' (models/gold_stage/poc_build_gus_culture_participation.sql); areas by name as printed (lower case), matched to the TERYT voivodeship names of dim_geography, 'polska' = Poland.

Evidence: warehouse/macros/sources/gus_culture_participation.sql

## GP-447 Gold registration of gus_dbw `observed`
- Given Silver of gus_dbw
- When shared Gold models build
- Then GUS DBW geography codes (D34 registration, docs/source-registration.md): territory names of the cross-section positions, generated from dim_geography, and seed dbw_area by position id (D46).

Evidence: warehouse/macros/sources/gus_dbw.sql

## GP-448 Gold registration of gus_exam_results `observed`
- Given Silver of gus_exam_results
- When shared Gold models build
- Then gus_exam_results (register PLS-025, #449): Gold registration, decision D34 (docs/source-registration.md). Block 'exam8' (models/gold_stage/poc_build_gus_exam_results.sql); areas by name as printed (the build joins lower case), matched to the TERYT voivodeship names of dim_geography, 'ogółem' = Poland.

Evidence: warehouse/macros/sources/gus_exam_results.sql

## GP-449 Gold registration of gus_health `observed`
- Given Silver of gus_health
- When shared Gold models build
- Then gus_health (register PLS-004, health family; #2451): Gold registration, decision D34 (docs/source-registration.md). Block 'health_care_resources' (models/gold_stage/poc_build_gus_health.sql); areas by name as printed (lower case), matched to the TERYT voivodeship names of dim_geography, 'polska' = Poland.

Evidence: warehouse/macros/sources/gus_health.sql

## GP-450 Gold registration of gus_nsp2021 `observed`
- Given Silver of gus_nsp2021
- When shared Gold models build
- Then gus_nsp2021 (register PLS-005): Gold registration, decision D34 (docs/source-registration.md). Blocks 'census_2021' and 'housing_2021' (#2921) (models/gold_stage/poc_build_gus_nsp2021.sql); areas by name as printed (lower case), matched to the TERYT voivodeship names of dim_geography, 'polska' = Poland.

Evidence: warehouse/macros/sources/gus_nsp2021.sql

## GP-451 Gold registration of gus_psr2020 `observed`
- Given Silver of gus_psr2020
- When shared Gold models build
- Then gus_psr2020 (register PLS-006): Gold registration, decision D34 (docs/source-registration.md). Blocks 'agricultural_census_2020' and 'agricultural_census_report' (the "Raport z wyników" annex, #2922) (models/gold_stage/poc_build_gus_psr2020.sql); areas by name as printed (lower case), matched to the TERYT voivodeship names of dim_geography, 'polska' = Poland.

Evidence: warehouse/macros/sources/gus_psr2020.sql

## GP-452 Gold registration of gus_strateg `observed`
- Given Silver of gus_strateg
- When shared Gold models build
- Then gus_strateg (register PLS-003, #2430): Gold registration, decision D34 (docs/source-registration.md). Block 'sor' (models/gold_stage/poc_build_gus_strateg.sql).

Evidence: warehouse/macros/sources/gus_strateg.sql

## GP-453 Gold registration of gus_teryt `observed`
- Given Silver of gus_teryt
- When shared Gold models build
- Then GUS TERYT (register PLS-007): Gold registration, decision D34 (docs/source-registration.md). Blocks 'terc' and 'simc' (models/gold_stage/poc_build_gus_teryt.sql, #1192): counts of register records per area.

Evidence: warehouse/macros/sources/gus_teryt.sql

## GP-454 Gold registration of gus_tourism `observed`
- Given Silver of gus_tourism
- When shared Gold models build
- Then gus_tourism (register PLS-035): Gold registration, decision D34 (docs/source-registration.md). Block 'accommodation' (models/gold_stage/poc_build_gus_tourism.sql); areas by name as printed (lower case), matched to the TERYT voivodeship names of dim_geography, 'polska' = Poland.

Evidence: warehouse/macros/sources/gus_tourism.sql

## GP-455 Gold registration of ilostat `observed`
- Given Silver of ilostat
- When shared Gold models build
- Then ILOSTAT (gold.build_ilostat, #2861): D34 registration (docs/source-registration.md).

Evidence: warehouse/macros/sources/ilostat.sql

## GP-456 Gold registration of imgw_api `observed`
- Given Silver of imgw_api
- When shared Gold models build
- Then imgw_api (register PL-ENV-008): Gold registration, decision D34 (docs/source-registration.md). Block 'synop_daily' (D) of models/gold_stage/poc_build_imgw_api.sql: Poland daily air temperature from the provisional API snapshots, status 'provisional'; geography PL in the build stage, no geography map.

Evidence: warehouse/macros/sources/imgw_api.sql

## GP-457 Gold registration of imgw_archive `observed`
- Given Silver of imgw_archive
- When shared Gold models build
- Then imgw_archive (register PL-ENV-009): Gold registration, decision D34 (docs/source-registration.md). Blocks 'synop_daily' (D, Poland) and 'synop_monthly' (M, Poland and voivodeships) of models/gold_stage/poc_build_imgw_archive.sql, aggregates of the daily synoptic station data. Area codes of the build stage: 'PL' for Poland and the 2-digit TERYT voivodeship code of the PRG boundary that contains the station (silver.prg_units, teryt_code), mapped here to the TERYT voivodeships of dim_geography (static: reads only `geo`).

Evidence: warehouse/macros/sources/imgw_archive.sql

## GP-458 Gold registration of internet_gov_broadband `observed`
- Given Silver of internet_gov_broadband
- When shared Gold models build
- Then internet_gov_broadband (register PL-ENV-034, #2963): Gold registration, decision D34 (docs/source-registration.md). Block 'coverage' (models/gold_stage/poc_build_internet_gov_broadband.sql). The report names voivodeships, not codes: Silver maps the 16 printed names to their TERC codes through the static list below (complete; the Silver test tests/internet_gov_broadband_coverage_complete.sql fails when a name is not in it or a voivodeship is missing), so the geography map reads codes, never names.

Evidence: warehouse/macros/sources/internet_gov_broadband.sql

## GP-459 Gold registration of irena_stat `observed`
- Given Silver of irena_stat
- When shared Gold models build
- Then irena_stat (register GL-035): Gold registration, decision D34 (docs/source-registration.md). Block 'elecstat' (models/gold_stage/poc_build_irena_stat.sql).

Evidence: warehouse/macros/sources/irena_stat.sql

## GP-460 Gold registration of itu_datahub `observed`
- Given Silver of itu_datahub
- When shared Gold models build
- Then itu_datahub (register GL-031): Gold registration, decision D34 (docs/source-registration.md). Block 'itu_dh' (models/gold_stage/poc_build_itu_datahub.sql).

Evidence: warehouse/macros/sources/itu_datahub.sql

## GP-461 Gold registration of kgpsp_interventions `observed`
- Given Silver of kgpsp_interventions
- When shared Gold models build
- Then kgpsp_interventions (register EX-003): Gold registration, decision D34 (docs/source-registration.md). Blocks 'incidents' (table 1) and 'casualties' (table 10) of models/gold_stage/poc_build_kgpsp_interventions.sql. Areas: the two-digit TERYT voivodeship code (silver.kgpsp_interventions_counts voivodeship_code), matched to dim_geography's terc_code; 'PL' = Poland. For the per-block tables (gold.observations, warehouse/entity/ gold_kgpsp_interventions_build.sql, #3508) also the gmina code WWPPGG of the 2023-on workbooks: TERC without the type digit, for gmina types 1, 2 and 3, the Warsaw districts (8) and the delegations of Kraków, Łódź, Poznań and Wrocław (9); the town and rural parts of an urban-rural gmina (4, 5) share its code and are not printed. Six digits, so these rows never meet the two-digit codes of the curated stage.

Evidence: warehouse/macros/sources/kgpsp_interventions.sql

## GP-462 Gold registration of knf_banking `observed`
- Given Silver of knf_banking
- When shared Gold models build
- Then knf_banking (register PLG-017): Gold registration, decision D34 (docs/source-registration.md). Block 'banking_sector' (models/gold_stage/poc_build_knf_banking.sql). Poland only: the build stage writes geography 'PL' itself, so no geography macro.

Evidence: warehouse/macros/sources/knf_banking.sql

## GP-463 Gold registration of knf_entities `observed`
- Given Silver of knf_entities
- When shared Gold models build
- Then KNF supervised entities, route 1: ESMA registers, home member state Poland (register PLG-016, #2994): Gold blocks of models/gold_stage/poc_build_knf_entities.sql. D34 registration (docs/source-registration.md).

Evidence: warehouse/macros/sources/knf_entities.sql

## GP-464 Gold registration of knf_espi `observed`
- Given Silver of knf_espi
- When shared Gold models build
- Then KNF ESPI issuer reports (gold.build_knf_espi, #1486): one block; Poland only (the list is the regulated market's), so no geography macro (the build stage writes PL). D34 registration (docs/source-registration.md).

Evidence: warehouse/macros/sources/knf_espi.sql

## GP-465 Gold registration of knf_pensions `observed`
- Given Silver of knf_pensions
- When shared Gold models build
- Then knf_pensions (register PLG-018): Gold registration, decision D34 (docs/source-registration.md). Block 'ppk_net_assets' (models/gold_stage/poc_build_knf_pensions.sql). Poland only: the build stage writes geography 'PL' itself, so no geography macro.

Evidence: warehouse/macros/sources/knf_pensions.sql

## GP-466 Gold registration of knf_warnings `observed`
- Given Silver of knf_warnings
- When shared Gold models build
- Then KNF public warning list (register PLG-019): the Gold block of models/gold_stage/poc_build_knf_warnings.sql. D34 registration (docs/source-registration.md).

Evidence: warehouse/macros/sources/knf_warnings.sql

## GP-467 Gold registration of kowr_markets `observed`
- Given Silver of kowr_markets
- When shared Gold models build
- Then kowr_markets (register PLS-033): Gold registration, decision D34 (docs/source-registration.md). Block 'fob_export_prices' (models/gold_stage/poc_build_kowr_markets.sql). Areas of the export ports: 'US' and 'FR' as ISO codes; 'BLACK_SEA' has no area and stays unmatched ('_X'). The by-rule stages (warehouse/entity/gold_kowr_markets_build*.sql, gold.observations) also use 'PL' (the Polish commodity exchanges) and the member-state names of the EU table as printed (the Bronze guard's list, ingestion/to_bronze/kowr_markets): each name to its country by ISO code, the EU average 'Średnio w UE' to EUROSTAT:EU27_2020 (the 27 member states the table prints). Static: the map never waits for this source.

Evidence: warehouse/macros/sources/kowr_markets.sql

## GP-468 Gold registration of kprm_work_list `observed`
- Given Silver of kprm_work_list
- When shared Gold models build
- Then Work list of the Council of Ministers (register PLG-034, #491): Gold block drafts_published (models/gold_stage/poc_build_kprm_work_list.sql). D34 registration (docs/source-registration.md).

Evidence: warehouse/macros/sources/kprm_work_list.sql

## GP-469 Gold registration of lasy_bdl `observed`
- Given Silver of lasy_bdl
- When shared Gold models build
- Then lasy_bdl (register PL-ENV-018): Gold registration, decision D34 (docs/source-registration.md). Block 'districts' (models/gold_stage/poc_build_lasy_bdl.sql): snapshot count and area of the State Forests' forest districts for Poland, the voivodeships and per regional directorate (RDLP). The WFS gives no territory attribute; the build places each district's point on its surface in a PRG gmina boundary (silver.prg_units), as build_pig_midas does. Source codes: 'PL' and the voivodeship's 2-digit TERYT code.

Evidence: warehouse/macros/sources/lasy_bdl.sql

## GP-470 Gold registration of mf_biala_lista `observed`
- Given Silver of mf_biala_lista
- When shared Gold models build
- Then Gold block (D34, docs/source-registration.md; moved here from the shared lists of macros/poc_blocks.sql on 27 November).

Evidence: warehouse/macros/sources/mf_biala_lista.sql

## GP-471 Gold registration of mf_jst_budgets `observed`
- Given Silver of mf_jst_budgets
- When shared Gold models build
- Then Gold block (D34, docs/source-registration.md; moved here from the shared lists of macros/poc_blocks.sql on 27 November).

Evidence: warehouse/macros/sources/mf_jst_budgets.sql

## GP-472 Gold registration of mf_public_debt `observed`
- Given Silver of mf_public_debt
- When shared Gold models build
- Then Gold block (D34, docs/source-registration.md; moved here from the shared lists of macros/poc_blocks.sql on 27 November).

Evidence: warehouse/macros/sources/mf_public_debt.sql

## GP-473 Gold registration of mrirw_zsrir `observed`
- Given Silver of mrirw_zsrir
- When shared Gold models build
- Then mrirw_zsrir (register PLS-032): Gold registration, decision D34 (docs/source-registration.md). Block 'purchase_prices' (models/gold_stage/poc_build_mrirw_zsrir.sql); the bulletins' monthly sheets are national, 'PL' = Poland. Static: the map never waits for this source.

Evidence: warehouse/macros/sources/mrirw_zsrir.sql

## GP-474 Gold registration of mrpips_social_assistance `observed`
- Given Silver of mrpips_social_assistance
- When shared Gold models build
- Then mrpips_social_assistance (register PLS-031): Gold registration, decision D34 (docs/source-registration.md). Block 'social_assistance' (models/gold_stage/poc_build_mrpips_social_assistance.sql); areas by name as printed (lower case), matched to the TERYT voivodeship names of dim_geography, 'polska' = Poland.

Evidence: warehouse/macros/sources/mrpips_social_assistance.sql

## GP-475 Gold registration of mrpips_unemployment `observed`
- Given Silver of mrpips_unemployment
- When shared Gold models build
- Then MRPiPS registered unemployment geography codes (D34 registration, docs/source-registration.md).

Evidence: warehouse/macros/sources/mrpips_unemployment.sql

## GP-476 Gold registration of ms_isws `observed`
- Given Silver of ms_isws
- When shared Gold models build
- Then ms_isws (register PLG-031): Gold registration, decision D34 (docs/source-registration.md). Block 'multi_year' (models/gold_stage/poc_build_ms_isws.sql); every table is national, so the one code 'PL' maps to Poland (a static list: the map never waits for the source's Silver table).

Evidence: warehouse/macros/sources/ms_isws.sql

## GP-477 Gold registration of ms_krs `observed`
- Given Silver of ms_krs
- When shared Gold models build
- Then Open KRS API (gold.build_ms_krs, gold.krs_entity, #1362): D34 registration (docs/source-registration.md). One block: counts of the entities loaded, by legal form and seat voivodeship, on the day of the newest request and by month of registration.

Evidence: warehouse/macros/sources/ms_krs.sql

## GP-478 Gold registration of mz_health_bulletin `observed`
- Given Silver of mz_health_bulletin
- When shared Gold models build
- Then mz_health_bulletin (register PLS-017, #2957): Gold registration, decision D34 (docs/source-registration.md). Block 'health_bulletin' (models/gold_stage/poc_build_mz_health_bulletin.sql); areas by name as printed (lower case), matched to the TERYT voivodeship names of dim_geography, 'polska' = Poland. A static list: the map reads no Silver table of this source, so it never waits for the source's first load (no poc_optional_ref needed).

Evidence: warehouse/macros/sources/mz_health_bulletin.sql

## GP-479 Gold registration of nbp `observed`
- Given Silver of nbp
- When shared Gold models build
- Then Gold block (D34, docs/source-registration.md; moved here from the shared lists of macros/poc_blocks.sql on 27 November).

Evidence: warehouse/macros/sources/nbp.sql

## GP-480 Gold registration of nbp_banking `observed`
- Given Silver of nbp_banking
- When shared Gold models build
- Then nbp_banking (registers PLG-038, PLG-044, PLG-037): Gold registration, decision D34 (docs/source-registration.md). Blocks 'capital_adequacy', 'credit_survey' and 'banking_sector' (models/gold_stage/poc_build_nbp_banking.sql). Poland only: the build stage writes geography 'PL' itself, so no geography macro.

Evidence: warehouse/macros/sources/nbp_banking.sql

## GP-481 Gold registration of nbp_bop `observed`
- Given Silver of nbp_bop
- When shared Gold models build
- Then NBP balance of payments and international investment position (gold.build_nbp_bop, #2780): one block per workbook (services: trade in services by partner, PLG-048); Poland only, so no geography macro (the build stage writes PL; trade partners are a breakdown). D34 registration (docs/source-registration.md).

Evidence: warehouse/macros/sources/nbp_bop.sql

## GP-482 Gold registration of nbp_financial `observed`
- Given Silver of nbp_financial
- When shared Gold models build
- Then nbp_financial (registers PLG-039, PLG-040): Gold registration, decision D34 (docs/source-registration.md). Blocks 'financial_accounts' and 'investment_funds' (models/gold_stage/poc_build_nbp_financial.sql). Poland only: the build stage writes geography 'PL' itself, so no geography macro.

Evidence: warehouse/macros/sources/nbp_financial.sql

## GP-483 Gold registration of nbp_interest_rates `observed`
- Given Silver of nbp_interest_rates
- When shared Gold models build
- Then NBP official interest rates (gold.build_nbp_interest_rates, #2737): one block; Poland only, so no geography macro (the build stage writes PL). D34 registration (docs/source-registration.md).

Evidence: warehouse/macros/sources/nbp_interest_rates.sql

## GP-484 Gold registration of nbp_markets `observed`
- Given Silver of nbp_markets
- When shared Gold models build
- Then nbp_markets (register PLG-043): Gold registration, decision D34 (docs/source-registration.md). Block 'auction_yields' (models/gold_stage/poc_build_nbp_markets.sql). Poland only: the build stage writes geography 'PL' itself, so no geography macro.

Evidence: warehouse/macros/sources/nbp_markets.sql

## GP-485 Gold registration of nbp_monetary `observed`
- Given Silver of nbp_monetary
- When shared Gold models build
- Then nbp_monetary (registers PLG-004, PLG-005): Gold registration, decision D34 (docs/source-registration.md). Block 'monetary' (models/gold_stage/poc_build_nbp_monetary.sql). Poland only: the build stage writes geography 'PL' itself, so no geography macro.

Evidence: warehouse/macros/sources/nbp_monetary.sql

## GP-486 Gold registration of nbp_monetary_policy `observed`
- Given Silver of nbp_monetary_policy
- When shared Gold models build
- Then nbp_monetary_policy (register PLG-042): Gold registration, decision D34 (docs/source-registration.md). Block 'monetary_policy_rates' (models/gold_stage/poc_build_nbp_monetary_policy.sql). Poland only: the build stage writes geography 'PL' itself, so no geography macro.

Evidence: warehouse/macros/sources/nbp_monetary_policy.sql

## GP-487 Gold registration of nbp_payments `observed`
- Given Silver of nbp_payments
- When shared Gold models build
- Then nbp_payments (registers PLG-041, PLG-045): Gold registration, decision D34 (docs/source-registration.md). Blocks 'cash' and 'cards' (models/gold_stage/poc_build_nbp_payments.sql). Poland only: the build stage writes geography 'PL' itself, so no geography macro.

Evidence: warehouse/macros/sources/nbp_payments.sql

## GP-488 Gold registration of nbp_prices `observed`
- Given Silver of nbp_prices
- When shared Gold models build
- Then nbp_prices (registers PLG-035, PLG-036): Gold registration, decision D34 (docs/source-registration.md). Blocks 'core_inflation' and 'inflation_expectations' (models/gold_stage/poc_build_nbp_prices.sql). Poland only: the build stage writes geography 'PL' itself, so no geography macro.

Evidence: warehouse/macros/sources/nbp_prices.sql

## GP-489 Gold registration of nbp_reserves `observed`
- Given Silver of nbp_reserves
- When shared Gold models build
- Then nbp_reserves (registers PLG-046, PLG-047): Gold registration, decision D34 (docs/source-registration.md). Blocks 'reserve_assets' and 'reserves_liquidity' (models/gold_stage/poc_build_nbp_reserves.sql). Poland only: the build stage writes geography 'PL' itself, so no geography macro.

Evidence: warehouse/macros/sources/nbp_reserves.sql

## GP-490 Gold registration of nfz_contracts `observed`
- Given Silver of nfz_contracts
- When shared Gold models build
- Then nfz_contracts (register PLS-014): Gold registration, decision D34 (docs/source-registration.md). Block 'agreements' (models/gold_stage/poc_build_nfz_contracts.sql). Areas: the 16 NFZ regional branches, one per voivodeship (branch codes 01-16 in the alphabetical order of the voivodeships, as the API documents them: 01 Dolnośląski ... 16 Zachodniopomorski), a static list matched to the TERYT voivodeship keys of dim_geography, so the map never waits for the source; 'all_branches' = Poland (zohelo's sum over the branches).

Evidence: warehouse/macros/sources/nfz_contracts.sql

## GP-491 Gold registration of nfz_pharmacy_refunds `observed`
- Given Silver of nfz_pharmacy_refunds
- When shared Gold models build
- Then NFZ pharmacy refunds (register PLS-013, #2930): the areas and ATC selections landed (entities <area>_<atc> of ingestion/to_landing/nfz_pharmacy_refunds/extract.py), one Gold block, and the geography: NFZ voivodeship codes 01..16 (alphabetical, NFZ order) → TERYT voivodeship (TERC:02 ... TERC:32), PL = no province filter. Static lists, so the geography map never waits for the source's Silver table.

Evidence: warehouse/macros/sources/nfz_pharmacy_refunds.sql

## GP-492 Gold registration of nfz_services `observed`
- Given Silver of nfz_services
- When shared Gold models build
- Then NFZ statistics API, services (gold.build_nfz_services, #2929): one block per catalog. D34 registration (docs/source-registration.md).

Evidence: warehouse/macros/sources/nfz_services.sql

## GP-493 Gold registration of nfz_waiting_times `observed`
- Given Silver of nfz_waiting_times
- When shared Gold models build
- Then nfz_waiting_times (register PLS-015, #2956): the typed snapshot rows both Silver models read, and the Gold registration (decision D34, docs/source-registration.md).

Evidence: warehouse/macros/sources/nfz_waiting_times.sql

## GP-494 Gold registration of nid_monuments `observed`
- Given Silver of nid_monuments
- When shared Gold models build
- Then nid_monuments (register PLS-026): Gold registration, decision D34 (docs/source-registration.md). Block 'register' (models/gold_stage/poc_build_nid_monuments.sql): counts of the NID register of immovable monuments by powiat, voivodeship and Poland. The lists name the powiat in each page header ("woj. opolskie – pow. brzeski", "pow. miejski Opole", "pow. grodzki Bydgoszcz", "pow. krakowski miejski"; the Warsaw list by district), never by code, so the powiat is matched by name within its voivodeship to the TERYT powiat names of dim_geography (a reported fallback: an unmatched name maps to _X and is counted by build_check). Source codes: '<voivodeship TERC>|<normalised powiat name>', 'woj:<voivodeship TERC>', 'PL'.

Evidence: warehouse/macros/sources/nid_monuments.sql

## GP-495 Gold registration of oecd `observed`
- Given Silver of oecd
- When shared Gold models build
- Then OECD geography codes (D34 registration, docs/source-registration.md).

Evidence: warehouse/macros/sources/oecd.sql

## GP-496 Gold registration of openalex `observed`
- Given Silver of openalex
- When shared Gold models build
- Then openalex (register CD-028, #2996): Gold registration, decision D34 (docs/source-registration.md). Blocks 'works_pl' and 'institutions_pl' of models/gold_stage/poc_build_openalex.sql (the names repeat the ones there). The area is Poland by the selection rule (institutions.country_code:PL; source code 'PL'): a static row, so the shared map reads no Silver table of this source.

Evidence: warehouse/macros/sources/openalex.sql

## GP-497 Gold registration of opendata_org `observed`
- Given Silver of opendata_org
- When shared Gold models build
- Then OpenData.org (BrightQuery) geography codes and Gold block (D34 registration, docs/source-registration.md).

Evidence: warehouse/macros/sources/opendata_org.sql

## GP-498 Gold registration of osm_poland `observed`
- Given Silver of osm_poland
- When shared Gold models build
- Then OpenStreetMap Poland (register CD-027): Gold blocks of models/gold_stage/poc_build_osm_poland.sql, one per counted tag key (KEYS of ingestion/to_landing/osm_poland/extract.py). D34 registration (docs/source-registration.md).

Evidence: warehouse/macros/sources/osm_poland.sql

## GP-499 Gold registration of otomoto `observed`
- Given Silver of otomoto
- When shared Gold models build
- Then otomoto (register CD-034, #3264): Gold registration, decision D34 (docs/source-registration.md). Block 'insights' (models/gold_stage/poc_build_otomoto.sql). The report covers Poland only: the one code 'PL', static, so the shared map reads no Silver table of this source.

Evidence: warehouse/macros/sources/otomoto.sql

## GP-500 Gold registration of owid `observed`
- Given Silver of owid
- When shared Gold models build
- Then Our World in Data (register CD-031, #2982): D34 registration (docs/source-registration.md).

Evidence: warehouse/macros/sources/owid.sql

## GP-501 Gold registration of pig_boreholes `observed`
- Given Silver of pig_boreholes
- When shared Gold models build
- Then pig_boreholes (register PL-ENV-014): Gold registration, decision D34 (docs/source-registration.md). Block 'boreholes' (models/gold_stage/poc_build_pig_boreholes.sql): snapshot counts of the CBDG borehole register for Poland, the voivodeships and the powiats. The build places each borehole's point in a PRG gmina boundary (silver.prg_units), as build_pig_midas does, and takes the powiat and voivodeship from the gmina's TERYT code. Source codes: 'PL', the voivodeship's 2-digit and the powiat's 4-digit TERYT code (static: read from geo only).

Evidence: warehouse/macros/sources/pig_boreholes.sql

## GP-502 Gold registration of pig_midas `observed`
- Given Silver of pig_midas
- When shared Gold models build
- Then pig_midas (register PL-ENV-015): Gold registration, decision D34 (docs/source-registration.md). Blocks 'deposits' and 'mining_areas' (models/gold_stage/poc_build_pig_midas.sql): snapshot counts of the MIDAS layers for Poland and the voivodeships. The WFS gives no territory attribute; the build places each contour's point on its surface in a PRG voivodeship boundary (silver.prg_units), as build_imgw_archive does for stations. Source codes: 'PL' and the voivodeship's 2-digit TERYT code.

Evidence: warehouse/macros/sources/pig_midas.sql

## GP-503 Gold registration of pkw `observed`
- Given Silver of pkw
- When shared Gold models build
- Then PKW election results (register PLG-029, #486): Gold registration, decision D34 (docs/source-registration.md). Blocks = election types (models/gold_stage/poc_build_pkw.sql). Geography from the static TERYT list of geo, never from the source's Silver table: voivodeship code WW, powiat WWPP, gmina WWPPGG (PKW prints no type digit: the gmina of types 1, 2, 3 or a Warsaw district, type 8; the town and rural parts of an urban-rural gmina, types 4 and 5, share the code and are not results areas), voivodeship names of the files without a code column, and the EP 2024 gmina rows of cities with powiat rights, printed by city and voivodeship name only (the town gmina, type 1, of a city powiat, powiat code 61 or higher, matched by name inside the voivodeship: a reported name fallback).

Evidence: warehouse/macros/sources/pkw.sql

## GP-504 Gold registration of policja_statistics `observed`
- Given Silver of policja_statistics
- When shared Gold models build
- Then policja_statistics (register PLG-033): Gold registration, decision D34 (docs/source-registration.md). Blocks = the category workbooks (models/gold_stage/poc_build_policja_statistics.sql). Areas by name as printed: 'Polska' = Poland, 'woj. <name>' = the TERYT voivodeship of that name (lower case) in dim_geography; the build stage drops a trailing note in brackets before the lookup ('woj. mazowieckie (KWP z/s w Radomiu i KSP Warszawa)'). The two police areas that split Mazowieckie ('teren działania KSP Warszawa', 'teren działania KWP z/s w Radomiu') have no official area and are not built. Static (reads only geo).

Evidence: warehouse/macros/sources/policja_statistics.sql

## GP-505 Gold registration of pse_reports `observed`
- Given Silver of pse_reports
- When shared Gold models build
- Then pse_reports (register PL-ENV-019): Gold registration, decision D34 (docs/source-registration.md). Blocks 'rce_pln' and 'his_wlk_cal' (models/gold_stage/poc_build_pse_reports.sql); every value is national, source code 'PL' = Poland. A static list: it reads neither the source's Silver tables nor any CTE it does not define, so the map never waits for the source.

Evidence: warehouse/macros/sources/pse_reports.sql

## GP-506 Gold registration of pzh_epimeld `observed`
- Given Silver of pzh_epimeld
- When shared Gold models build
- Then pzh_epimeld (register PLS-019): Gold registration, decision D34 (docs/source-registration.md). Block 'annual' (models/gold_stage/poc_build_pzh_epimeld.sql). Areas: 'PL' (the bulletins' POLSKA row) and the TERYT voivodeship codes (the bulletins number voivodeships 1-16 alphabetically; Silver turns number n into code 2n). A static list from geo, so the map never waits for the source's Silver table.

Evidence: warehouse/macros/sources/pzh_epimeld.sql

## GP-507 Gold registration of radon `observed`
- Given Silver of radon
- When shared Gold models build
- Then RAD-on / POL-on (register PLS-023; gold.build_radon, gold.radon_institution, gold.radon_study_programme, #2990): D34 registration (docs/source-registration.md). Two blocks: operating institutions and study programmes in operation, counted on the day of the newest download, by voivodeship.

Evidence: warehouse/macros/sources/radon.sql

## GP-508 Gold registration of rpwdl `observed`
- Given Silver of rpwdl
- When shared Gold models build
- Then rpwdl (register PLS-020): Silver helpers, Gold registration (D34, docs/source-registration.md) and geography. The register files write the text NULL for an empty field and 'brak wpisu' ("no entry") in some code columns; both are missing values, never zero.

Evidence: warehouse/macros/sources/rpwdl.sql

## GP-509 Gold registration of rspo `observed`
- Given Silver of rspo
- When shared Gold models build
- Then rspo (register PLS-021): Silver helpers, Gold registration (D34, docs/source-registration.md) and geography. The yearly lists store an empty field as an empty cell (NULL, 2020-2024) or an empty string (2025); both are missing values, never zero.

Evidence: warehouse/macros/sources/rspo.sql

## GP-510 Gold registration of sdds_calendar `observed`
- Given Silver of sdds_calendar
- When shared Gold models build
- Then SDDS advance release calendar of Poland (registers TP-012 NBP, TP-013 Ministry of Finance): the Gold block of models/gold_stage/poc_build_sdds_calendar.sql. D34 registration (docs/source-registration.md).

Evidence: warehouse/macros/sources/sdds_calendar.sql

## GP-511 Gold registration of sejm `observed`
- Given Silver of sejm
- When shared Gold models build
- Then Sejm API (register PLG-024, #481): Gold blocks sitting_days, votings and prints (models/gold_stage/poc_build_sejm.sql). D34 registration (docs/source-registration.md).

Evidence: warehouse/macros/sources/sejm.sql

## GP-512 Gold registration of senat `observed`
- Given Silver of senat
- When shared Gold models build
- Then Senate of the Republic of Poland (register PLG-025, #482, route O50): Gold blocks sitting_days and votes (models/gold_stage/poc_build_senat.sql). D34 registration (docs/source-registration.md).

Evidence: warehouse/macros/sources/senat.sql

## GP-513 Gold registration of sw_statistics `observed`
- Given Silver of sw_statistics
- When shared Gold models build
- Then sw_statistics (register PLG-032, #3428): Gold registration, decision D34 (docs/source-registration.md). Block 'monthly' (models/gold_stage/poc_build_sw_statistics.sql); every table is national (districts are a breakdown), so the one code 'PL' maps to Poland (a static list: the map never waits for the source's Silver table).

Evidence: warehouse/macros/sources/sw_statistics.sql

## GP-514 Gold registration of ted_notices `observed`
- Given Silver of ted_notices
- When shared Gold models build
- Then ted_notices (register PLG-023): Gold registration, decision D34 (docs/source-registration.md). Block 'notices' (models/gold_stage/poc_build_ted_notices.sql): monthly counts of TED notices of Polish buyers. Areas: 'POL' (the buyer country of every notice loaded) = Poland; the buyer's NUTS code (eForms BT-507) reduced to its NUTS 2 region, and PL91/PL92 to 'PL9', matched to the voivodeships of poc_nuts_pl(), read through the helper CTE ted_notices_nuts_pl (poc_map_geography has no CTE named nuts_pl; poc_dim_geography's is local to it).

Evidence: warehouse/macros/sources/ted_notices.sql

## GP-515 Gold registration of ulc_airports `observed`
- Given Silver of ulc_airports
- When shared Gold models build
- Then ulc_airports (register PL-ENV-026): the airports of the ULC tables and the Gold registration, decision D34 (docs/source-registration.md). The tables name airports only (no ICAO or IATA code), in changing spellings ("1. Warszawa im. Chopina", "Lotnisko Chopina w Warszawie"); poc_ulc_airports_list() is the correspondence of this build: one row per airport, its ICAO and IATA codes, the TERYT voivodeship it lies in and a pattern that matches every printed name of it (lower case) and no other row's names. '_T' = the tables' total row "Suma" (all listed airports, Poland). The Silver model fails (not_null airport_code) on a printed name that matches none or several.

Evidence: warehouse/macros/sources/ulc_airports.sql

## GP-516 Gold registration of un_sdg `observed`
- Given Silver of un_sdg
- When shared Gold models build
- Then un_sdg (register GL-018): Gold registration, decision D34 (docs/source-registration.md). Block 'sdg_observations' (models/gold_stage/poc_build_un_sdg.sql). breakdown_dataset: the combination dimension's dataset is the measure (`un_sdg:sdg_observations:<Units>:<SeriesCode>`): the block holds 40 breakdown dimensions, each SDG series at most eight (P3 PR 3 trial 48410506015; #3649). If a release pushes a series above eight, the deferred member bridge is built for the dbt tables; the slot columns are not widened.

Evidence: warehouse/macros/sources/un_sdg.sql

## GP-517 Gold registration of un_wpp `observed`
- Given Silver of un_wpp
- When shared Gold models build
- Then UN WPP geography codes (D34 registration, docs/source-registration.md).

Evidence: warehouse/macros/sources/un_wpp.sql

## GP-518 Gold registration of unctad `observed`
- Given Silver of unctad
- When shared Gold models build
- Then UNCTAD geography codes (D34 registration, docs/source-registration.md). Reads the source's own Silver data through poc_optional_ref, so models/gold_stage/poc_map_geography.sql lists those models in its config meta `optional_parents` (ops/repo_check.py pairs the two).

Evidence: warehouse/macros/sources/unctad.sql

## GP-519 Gold registration of undata `observed`
- Given Silver of undata
- When shared Gold models build
- Then UNdata, UN Statistical Yearbook (gold.build_undata, #2861): D34 registration (docs/source-registration.md).

Evidence: warehouse/macros/sources/undata.sql

## GP-520 Gold registration of undp_hdr `observed`
- Given Silver of undp_hdr
- When shared Gold models build
- Then UNDP Human Development Report (gold.build_undp_hdr, #2861): D34 registration (docs/source-registration.md).

Evidence: warehouse/macros/sources/undp_hdr.sql

## GP-521 Gold registration of unece `observed`
- Given Silver of unece
- When shared Gold models build
- Then UNECE Statistical Database, economic statistics (gold.build_unece, #2861, #2885): D34 registration (docs/source-registration.md). Shapes and codes read from silver.unece_observations by Dev probe 43304159871 (29 tables, 2,436,893 rows, each table one frequency, no status flags).

Evidence: warehouse/macros/sources/unece.sql

## GP-522 Gold registration of unesco_uis `observed`
- Given Silver of unesco_uis
- When shared Gold models build
- Then UNESCO UIS geography codes (D34 registration, docs/source-registration.md). Reads the source's own Silver data through poc_optional_ref, so models/gold_stage/poc_map_geography.sql lists those models in its config meta `optional_parents` (ops/repo_check.py pairs the two).

Evidence: warehouse/macros/sources/unesco_uis.sql

## GP-523 Gold registration of unhcr `observed`
- Given Silver of unhcr
- When shared Gold models build
- Then UNHCR geography codes (D34 registration, docs/source-registration.md).

Evidence: warehouse/macros/sources/unhcr.sql

## GP-524 Gold registration of uokik_decisions `observed`
- Given Silver of uokik_decisions
- When shared Gold models build
- Then Decisions of the President of UOKiK (register PLG-020) and concentration decisions among them (PLG-021): Gold blocks of models/gold_stage/poc_build_uokik_decisions.sql. D34 registration (docs/source-registration.md).

Evidence: warehouse/macros/sources/uokik_decisions.sql

## GP-525 Gold registration of uprp_statistics `observed`
- Given Silver of uprp_statistics
- When shared Gold models build
- Then uprp_statistics (register EX-001): Gold registration, decision D34 (docs/source-registration.md). Block 'annual_reports' (models/gold_stage/poc_build_uprp_statistics.sql). The reports give Poland only: 'polska' = PL, a static code, so the shared map reads no Silver table of this source.

Evidence: warehouse/macros/sources/uprp_statistics.sql

## GP-526 Gold registration of ure_prices `observed`
- Given Silver of ure_prices
- When shared Gold models build
- Then ure_prices (register PL-ENV-020, #2870): Gold registration, decision D34 (docs/source-registration.md). Block 'energy_prices' (models/gold_stage/poc_build_ure_prices.sql). Poland only: a static list, the map reads no Silver table of this source, so it never waits for the source's first load.

Evidence: warehouse/macros/sources/ure_prices.sql

## GP-527 Gold registration of uzp_bzp `observed`
- Given Silver of uzp_bzp
- When shared Gold models build
- Then uzp_bzp (register PLG-022): Gold registration, decision D34 (docs/source-registration.md). Block 'notices' (models/gold_stage/poc_build_uzp_bzp.sql): monthly counts of BZP contract and result notices and the value of the contracts their result notices report. Areas: 'POL' (every notice: BZP is the Polish national bulletin) = Poland; the contracting authority's voivodeship as published (SL.MT.007: 'PL' + the TERYT voivodeship code, 'PL14' = mazowieckie) = 'TERC:<code>', from the static NUTS list read through the helper CTE uzp_bzp_nuts_pl (one 'wojewodztwo' row per voivodeship code; poc_map_geography has no CTE named nuts_pl).

Evidence: warehouse/macros/sources/uzp_bzp.sql

## GP-528 Gold registration of who `observed`
- Given Silver of who
- When shared Gold models build
- Then WHO data.who.int geography codes (D34 registration, docs/source-registration.md). Reads the source's own Silver data through poc_optional_ref, so models/gold_stage/poc_map_geography.sql lists those models in its config meta `optional_parents` (ops/repo_check.py pairs the two).

Evidence: warehouse/macros/sources/who.sql

## GP-529 Gold registration of wipo_ip_stats `observed`
- Given Silver of wipo_ip_stats
- When shared Gold models build
- Then wipo_ip_stats (register GL-032): Gold registration, decision D34 (docs/source-registration.md). Four blocks, one per published count file (models/gold_stage/poc_build_wipo_ip_stats.sql).

Evidence: warehouse/macros/sources/wipo_ip_stats.sql

## GP-530 Gold registration of wody_polskie_apgw `observed`
- Given Silver of wody_polskie_apgw
- When shared Gold models build
- Then Wody Polskie aPGW (register PL-ENV-013, #3313): Gold registration, decision D34 (docs/source-registration.md). Block 'water_bodies' (models/gold_stage/poc_build_wody_polskie_apgw.sql): surface and groundwater bodies of the river basin management plans and their published areas, Poland (by river basin district) and voivodeships.

Evidence: warehouse/macros/sources/wody_polskie_apgw.sql

## GP-531 Gold registration of world_bank_edstats `observed`
- Given Silver of world_bank_edstats
- When shared Gold models build
- Then OECD PISA mean scores through the World Bank EdStats republication (gold.build_world_bank_edstats): one block per subject; areas: EU27 members (ISO alpha-3 through dim_geography.iso3).

Evidence: warehouse/macros/sources/world_bank_edstats.sql

## GP-532 Gold registration of world_bank_es `observed`
- Given Silver of world_bank_es
- When shared Gold models build
- Then world_bank_es (register GL-010): Gold registration, decision D34 (docs/source-registration.md). Block 'wb_es' (models/gold_stage/poc_build_world_bank_es.sql).

Evidence: warehouse/macros/sources/world_bank_es.sql

## GP-533 Gold registration of world_bank_findex `observed`
- Given Silver of world_bank_findex
- When shared Gold models build
- Then World Bank Findex geography codes (D34 registration, docs/source-registration.md).

Evidence: warehouse/macros/sources/world_bank_findex.sql

## GP-534 Gold registration of world_bank_gem `observed`
- Given Silver of world_bank_gem
- When shared Gold models build
- Then World Bank GEM series built (gold.build_world_bank_gem): one block per landed series (entity series_<id>), the frequency built and the unit as GEM names it; areas: EU27 members (ISO alpha-3 through dim_geography.iso3).

Evidence: warehouse/macros/sources/world_bank_gem.sql

## GP-535 Gold registration of world_bank_icp `observed`
- Given Silver of world_bank_icp
- When shared Gold models build
- Then World Bank ICP geography codes (D34 registration, docs/source-registration.md).

Evidence: warehouse/macros/sources/world_bank_icp.sql

## GP-536 Gold registration of world_bank_ids `observed`
- Given Silver of world_bank_ids
- When shared Gold models build
- Then World Bank IDS geography codes (D34 registration, docs/source-registration.md).

Evidence: warehouse/macros/sources/world_bank_ids.sql

## GP-537 Gold registration of world_bank_wdi `observed`
- Given Silver of world_bank_wdi
- When shared Gold models build
- Then World Bank WDI geography codes (D34 registration, docs/source-registration.md).

Evidence: warehouse/macros/sources/world_bank_wdi.sql

## GP-538 Gold registration of world_bank_wgi `observed`
- Given Silver of world_bank_wgi
- When shared Gold models build
- Then World Bank WGI geography codes (D34 registration, docs/source-registration.md).

Evidence: warehouse/macros/sources/world_bank_wgi.sql

## GP-539 Gold registration of wto_stats `observed`
- Given Silver of wto_stats
- When shared Gold models build
- Then wto_stats (register GL-020): Gold registration, decision D34 (docs/source-registration.md). Block 'batis' (models/gold_stage/poc_build_wto_stats.sql).

Evidence: warehouse/macros/sources/wto_stats.sql

## GP-540 Gold registration of xbrl_filings `observed`
- Given Silver of xbrl_filings
- When shared Gold models build
- Then xbrl_filings (register CD-013): Gold registration, decision D34 (docs/source-registration.md). Block 'esef_reports' (models/gold_stage/poc_build_xbrl_filings.sql): counts for Poland only, geography PL set in the build stage, so no geography macro.

Evidence: warehouse/macros/sources/xbrl_filings.sql

## GP-541 Gold registration of zus_psz `observed`
- Given Silver of zus_psz
- When shared Gold models build
- Then ZUS statistical portal geography codes (D34 registration, docs/source-registration.md).

Evidence: warehouse/macros/sources/zus_psz.sql

## GP-542 Gold registration of zus_yearbook `observed`
- Given Silver of zus_yearbook
- When shared Gold models build
- Then zus_yearbook (register PLS-010): Gold registration, decision D34 (docs/source-registration.md). Blocks 'payers_voiv' and 'insured_voiv' (models/gold_stage/poc_build_zus_yearbook.sql); areas by name as printed (lower case), matched to the TERYT voivodeship names of dim_geography, 'polska' = Poland.

Evidence: warehouse/macros/sources/zus_yearbook.sql

## Coverage: code paths and requirements

| Path | Requirements |
|---|---|
| `warehouse/macros/sources/arimr_payments.sql` | GP-404 |
| `warehouse/macros/sources/barometr_zawodow.sql` | GP-405 |
| `warehouse/macros/sources/bis.sql` | GP-406 |
| `warehouse/macros/sources/cckp_era5.sql` | GP-407 |
| `warehouse/macros/sources/ceidg.sql` | GP-408 |
| `warehouse/macros/sources/cepik.sql` | GP-409 |
| `warehouse/macros/sources/cez_ari.sql` | GP-410 |
| `warehouse/macros/sources/cez_care_reports.sql` | GP-411 |
| `warehouse/macros/sources/cez_open_data.sql` | GP-412 |
| `warehouse/macros/sources/cez_registers.sql` | GP-413 |
| `warehouse/macros/sources/cie_sio.sql` | GP-414 |
| `warehouse/macros/sources/companies_house.sql` | GP-415 |
| `warehouse/macros/sources/crossref.sql` | GP-416 |
| `warehouse/macros/sources/dane_gov_pl.sql` | GP-417 |
| `warehouse/macros/sources/ecb.sql` | GP-418 |
| `warehouse/macros/sources/eea.sql` | GP-419 |
| `warehouse/macros/sources/eli_pl.sql` | GP-420 |
| `warehouse/macros/sources/entsog.sql` | GP-421 |
| `warehouse/macros/sources/epo_statistics.sql` | GP-422 |
| `warehouse/macros/sources/eurostat.sql` | GP-423 |
| `warehouse/macros/sources/faostat.sql` | GP-424 |
| `warehouse/macros/sources/gddkia_gpr.sql` | GP-425 |
| `warehouse/macros/sources/gddkia_mop.sql` | GP-426 |
| `warehouse/macros/sources/gios_air_quality.sql` | GP-427 |
| `warehouse/macros/sources/gios_groundwater.sql` | GP-428 |
| `warehouse/macros/sources/gios_surface_water.sql` | GP-429 |
| `warehouse/macros/sources/gis_sanitary.sql` | GP-430 |
| `warehouse/macros/sources/gleif.sql` | GP-431 |
| `warehouse/macros/sources/gpw_ebi.sql` | GP-432 |
| `warehouse/macros/sources/gtfs_gdansk.sql` | GP-433 |
| `warehouse/macros/sources/gtfs_krakow.sql` | GP-434 |
| `warehouse/macros/sources/gtfs_poznan.sql` | GP-435 |
| `warehouse/macros/sources/gtfs_wroclaw.sql` | GP-436 |
| `warehouse/macros/sources/gugik_bdot10k.sql` | GP-437 |
| `warehouse/macros/sources/gugik_egib.sql` | GP-438 |
| `warehouse/macros/sources/gugik_nmt.sql` | GP-439 |
| `warehouse/macros/sources/gugik_orto.sql` | GP-440 |
| `warehouse/macros/sources/gugik_prg.sql` | GP-441 |
| `warehouse/macros/sources/gugik_prng.sql` | GP-442 |
| `warehouse/macros/sources/gunb_rwdz.sql` | GP-443 |
| `warehouse/macros/sources/gus_bdl.sql` | GP-444 |
| `warehouse/macros/sources/gus_culture.sql` | GP-445 |
| `warehouse/macros/sources/gus_culture_participation.sql` | GP-446 |
| `warehouse/macros/sources/gus_dbw.sql` | GP-447 |
| `warehouse/macros/sources/gus_exam_results.sql` | GP-448 |
| `warehouse/macros/sources/gus_health.sql` | GP-449 |
| `warehouse/macros/sources/gus_nsp2021.sql` | GP-450 |
| `warehouse/macros/sources/gus_psr2020.sql` | GP-451 |
| `warehouse/macros/sources/gus_strateg.sql` | GP-452 |
| `warehouse/macros/sources/gus_teryt.sql` | GP-453 |
| `warehouse/macros/sources/gus_tourism.sql` | GP-454 |
| `warehouse/macros/sources/ilostat.sql` | GP-455 |
| `warehouse/macros/sources/imgw_api.sql` | GP-456 |
| `warehouse/macros/sources/imgw_archive.sql` | GP-457 |
| `warehouse/macros/sources/internet_gov_broadband.sql` | GP-458 |
| `warehouse/macros/sources/irena_stat.sql` | GP-459 |
| `warehouse/macros/sources/itu_datahub.sql` | GP-460 |
| `warehouse/macros/sources/kgpsp_interventions.sql` | GP-461 |
| `warehouse/macros/sources/knf_banking.sql` | GP-462 |
| `warehouse/macros/sources/knf_entities.sql` | GP-463 |
| `warehouse/macros/sources/knf_espi.sql` | GP-464 |
| `warehouse/macros/sources/knf_pensions.sql` | GP-465 |
| `warehouse/macros/sources/knf_warnings.sql` | GP-466 |
| `warehouse/macros/sources/kowr_markets.sql` | GP-467 |
| `warehouse/macros/sources/kprm_work_list.sql` | GP-468 |
| `warehouse/macros/sources/lasy_bdl.sql` | GP-469 |
| `warehouse/macros/sources/mf_biala_lista.sql` | GP-470 |
| `warehouse/macros/sources/mf_jst_budgets.sql` | GP-471 |
| `warehouse/macros/sources/mf_public_debt.sql` | GP-472 |
| `warehouse/macros/sources/mrirw_zsrir.sql` | GP-473 |
| `warehouse/macros/sources/mrpips_social_assistance.sql` | GP-474 |
| `warehouse/macros/sources/mrpips_unemployment.sql` | GP-475 |
| `warehouse/macros/sources/ms_isws.sql` | GP-476 |
| `warehouse/macros/sources/ms_krs.sql` | GP-477 |
| `warehouse/macros/sources/mz_health_bulletin.sql` | GP-478 |
| `warehouse/macros/sources/nbp.sql` | GP-479 |
| `warehouse/macros/sources/nbp_banking.sql` | GP-480 |
| `warehouse/macros/sources/nbp_bop.sql` | GP-481 |
| `warehouse/macros/sources/nbp_financial.sql` | GP-482 |
| `warehouse/macros/sources/nbp_interest_rates.sql` | GP-483 |
| `warehouse/macros/sources/nbp_markets.sql` | GP-484 |
| `warehouse/macros/sources/nbp_monetary.sql` | GP-485 |
| `warehouse/macros/sources/nbp_monetary_policy.sql` | GP-486 |
| `warehouse/macros/sources/nbp_payments.sql` | GP-487 |
| `warehouse/macros/sources/nbp_prices.sql` | GP-488 |
| `warehouse/macros/sources/nbp_reserves.sql` | GP-489 |
| `warehouse/macros/sources/nfz_contracts.sql` | GP-490 |
| `warehouse/macros/sources/nfz_pharmacy_refunds.sql` | GP-491 |
| `warehouse/macros/sources/nfz_services.sql` | GP-492 |
| `warehouse/macros/sources/nfz_waiting_times.sql` | GP-493 |
| `warehouse/macros/sources/nid_monuments.sql` | GP-494 |
| `warehouse/macros/sources/oecd.sql` | GP-495 |
| `warehouse/macros/sources/openalex.sql` | GP-496 |
| `warehouse/macros/sources/opendata_org.sql` | GP-497 |
| `warehouse/macros/sources/osm_poland.sql` | GP-498 |
| `warehouse/macros/sources/otomoto.sql` | GP-499 |
| `warehouse/macros/sources/owid.sql` | GP-500 |
| `warehouse/macros/sources/pig_boreholes.sql` | GP-501 |
| `warehouse/macros/sources/pig_midas.sql` | GP-502 |
| `warehouse/macros/sources/pkw.sql` | GP-503 |
| `warehouse/macros/sources/policja_statistics.sql` | GP-504 |
| `warehouse/macros/sources/pse_reports.sql` | GP-505 |
| `warehouse/macros/sources/pzh_epimeld.sql` | GP-506 |
| `warehouse/macros/sources/radon.sql` | GP-507 |
| `warehouse/macros/sources/rpwdl.sql` | GP-508 |
| `warehouse/macros/sources/rspo.sql` | GP-509 |
| `warehouse/macros/sources/sdds_calendar.sql` | GP-510 |
| `warehouse/macros/sources/sejm.sql` | GP-511 |
| `warehouse/macros/sources/senat.sql` | GP-512 |
| `warehouse/macros/sources/sw_statistics.sql` | GP-513 |
| `warehouse/macros/sources/ted_notices.sql` | GP-514 |
| `warehouse/macros/sources/ulc_airports.sql` | GP-515 |
| `warehouse/macros/sources/un_sdg.sql` | GP-516 |
| `warehouse/macros/sources/un_wpp.sql` | GP-517 |
| `warehouse/macros/sources/unctad.sql` | GP-518 |
| `warehouse/macros/sources/undata.sql` | GP-519 |
| `warehouse/macros/sources/undp_hdr.sql` | GP-520 |
| `warehouse/macros/sources/unece.sql` | GP-521 |
| `warehouse/macros/sources/unesco_uis.sql` | GP-522 |
| `warehouse/macros/sources/unhcr.sql` | GP-523 |
| `warehouse/macros/sources/uokik_decisions.sql` | GP-524 |
| `warehouse/macros/sources/uprp_statistics.sql` | GP-525 |
| `warehouse/macros/sources/ure_prices.sql` | GP-526 |
| `warehouse/macros/sources/uzp_bzp.sql` | GP-527 |
| `warehouse/macros/sources/who.sql` | GP-528 |
| `warehouse/macros/sources/wipo_ip_stats.sql` | GP-529 |
| `warehouse/macros/sources/wody_polskie_apgw.sql` | GP-530 |
| `warehouse/macros/sources/world_bank_edstats.sql` | GP-531 |
| `warehouse/macros/sources/world_bank_es.sql` | GP-532 |
| `warehouse/macros/sources/world_bank_findex.sql` | GP-533 |
| `warehouse/macros/sources/world_bank_gem.sql` | GP-534 |
| `warehouse/macros/sources/world_bank_icp.sql` | GP-535 |
| `warehouse/macros/sources/world_bank_ids.sql` | GP-536 |
| `warehouse/macros/sources/world_bank_wdi.sql` | GP-537 |
| `warehouse/macros/sources/world_bank_wgi.sql` | GP-538 |
| `warehouse/macros/sources/wto_stats.sql` | GP-539 |
| `warehouse/macros/sources/xbrl_filings.sql` | GP-540 |
| `warehouse/macros/sources/zus_psz.sql` | GP-541 |
| `warehouse/macros/sources/zus_yearbook.sql` | GP-542 |
| `warehouse/models/gold/_arimr_payments.yml` | GP-175 |
| `warehouse/models/gold/_barometr_zawodow.yml` | GP-176 |
| `warehouse/models/gold/_bis.yml` | GP-178 |
| `warehouse/models/gold/_cckp_era5.yml` | GP-179 |
| `warehouse/models/gold/_ceidg.yml` | GP-180 |
| `warehouse/models/gold/_cepik.yml` | GP-181 |
| `warehouse/models/gold/_cez_care_reports.yml` | GP-182 |
| `warehouse/models/gold/_cez_open_data.yml` | GP-183 |
| `warehouse/models/gold/_cez_registers.yml` | GP-34, GP-35, GP-36, GP-184 |
| `warehouse/models/gold/_cie_sio.yml` | GP-186 |
| `warehouse/models/gold/_companies_house.yml` | GP-37, GP-187 |
| `warehouse/models/gold/_crossref.yml` | GP-188 |
| `warehouse/models/gold/_dane_gov_pl.yml` | GP-110, GP-189 |
| `warehouse/models/gold/_eli_pl.yml` | GP-106, GP-193 |
| `warehouse/models/gold/_entsog.yml` | GP-194 |
| `warehouse/models/gold/_epo_statistics.yml` | GP-195 |
| `warehouse/models/gold/_eurostat.yml` | GP-320 |
| `warehouse/models/gold/_gddkia_gpr.yml` | GP-199 |
| `warehouse/models/gold/_gddkia_mop.yml` | GP-96, GP-200 |
| `warehouse/models/gold/_gdos_crfop.yml` | GP-131 |
| `warehouse/models/gold/_gios_air_quality.yml` | GP-201, GP-314 |
| `warehouse/models/gold/_gios_groundwater.yml` | GP-202 |
| `warehouse/models/gold/_gios_surface_water.yml` | GP-203 |
| `warehouse/models/gold/_gis_sanitary.yml` | GP-204 |
| `warehouse/models/gold/_gleif.yml` | GP-205 |
| `warehouse/models/gold/_gold.yml` | GP-33, GP-97, GP-98, GP-120, GP-121, GP-122, GP-123, GP-124 … |
| `warehouse/models/gold/_gpw_ebi.yml` | GP-94, GP-206 |
| `warehouse/models/gold/_gtfs_gdansk.yml` | GP-162, GP-166, GP-207 |
| `warehouse/models/gold/_gtfs_krakow.yml` | GP-163, GP-167, GP-208 |
| `warehouse/models/gold/_gtfs_poznan.yml` | GP-164, GP-168, GP-209 |
| `warehouse/models/gold/_gtfs_wroclaw.yml` | GP-165, GP-169, GP-210 |
| `warehouse/models/gold/_gugik_bdot10k.yml` | GP-211 |
| `warehouse/models/gold/_gugik_egib.yml` | GP-212 |
| `warehouse/models/gold/_gugik_nmt.yml` | GP-213 |
| `warehouse/models/gold/_gugik_orto.yml` | GP-214 |
| `warehouse/models/gold/_gugik_prg.yml` | GP-277, GP-317 |
| `warehouse/models/gold/_gugik_prng.yml` | GP-138, GP-215 |
| `warehouse/models/gold/_gunb_rwdz.yml` | GP-216 |
| `warehouse/models/gold/_gus_dbw.yml` | GP-318, GP-319 |
| `warehouse/models/gold/_gus_exam_results.yml` | GP-219 |
| `warehouse/models/gold/_gus_health.yml` | GP-220 |
| `warehouse/models/gold/_gus_nsp2021.yml` | GP-221 |
| `warehouse/models/gold/_gus_psr2020.yml` | GP-222 |
| `warehouse/models/gold/_gus_strateg.yml` | GP-223 |
| `warehouse/models/gold/_gus_teryt.yml` | GP-157, GP-224 |
| `warehouse/models/gold/_ilostat.yml` | GP-228 |
| `warehouse/models/gold/_imgw_api.yml` | GP-229 |
| `warehouse/models/gold/_imgw_archive.yml` | GP-230 |
| `warehouse/models/gold/_internet_gov_broadband.yml` | GP-231 |
| `warehouse/models/gold/_irena_stat.yml` | GP-232 |
| `warehouse/models/gold/_itu_datahub.yml` | GP-233 |
| `warehouse/models/gold/_kgpsp_interventions.yml` | GP-234 |
| `warehouse/models/gold/_knf_banking.yml` | GP-235 |
| `warehouse/models/gold/_knf_entities.yml` | GP-102, GP-236 |
| `warehouse/models/gold/_knf_espi.yml` | GP-95, GP-237 |
| `warehouse/models/gold/_knf_pensions.yml` | GP-238 |
| `warehouse/models/gold/_knf_warnings.yml` | GP-103, GP-239 |
| `warehouse/models/gold/_kowr_markets.yml` | GP-240 |
| `warehouse/models/gold/_kprm_work_list.yml` | GP-100, GP-241 |
| `warehouse/models/gold/_lasy_bdl.yml` | GP-242 |
| `warehouse/models/gold/_mf_biala_lista.yml` | GP-243 |
| `warehouse/models/gold/_mrirw_zsrir.yml` | GP-245 |
| `warehouse/models/gold/_ms_isws.yml` | GP-248 |
| `warehouse/models/gold/_ms_krs.yml` | GP-105, GP-249 |
| `warehouse/models/gold/_mz_health_bulletin.yml` | GP-250 |
| `warehouse/models/gold/_nbp_banking.yml` | GP-252 |
| `warehouse/models/gold/_nbp_financial.yml` | GP-254 |
| `warehouse/models/gold/_nbp_markets.yml` | GP-256 |
| `warehouse/models/gold/_nbp_monetary.yml` | GP-257 |
| `warehouse/models/gold/_nbp_monetary_policy.yml` | GP-258 |
| `warehouse/models/gold/_nbp_payments.yml` | GP-259 |
| `warehouse/models/gold/_nbp_prices.yml` | GP-260 |
| `warehouse/models/gold/_nbp_reserves.yml` | GP-261 |
| `warehouse/models/gold/_nfz_contracts.yml` | GP-107, GP-108, GP-262 |
| `warehouse/models/gold/_nfz_pharmacy_refunds.yml` | GP-263 |
| `warehouse/models/gold/_nfz_services.yml` | GP-264 |
| `warehouse/models/gold/_nfz_waiting_times.yml` | GP-265 |
| `warehouse/models/gold/_nid_monuments.yml` | GP-109, GP-266 |
| `warehouse/models/gold/_oecd.yml` | GP-267 |
| `warehouse/models/gold/_openalex.yml` | GP-101, GP-268 |
| `warehouse/models/gold/_opendata_org.yml` | GP-269 |
| `warehouse/models/gold/_osm_poland.yml` | GP-270 |
| `warehouse/models/gold/_otomoto.yml` | GP-271 |
| `warehouse/models/gold/_owid.yml` | GP-272 |
| `warehouse/models/gold/_pig_boreholes.yml` | GP-115, GP-273 |
| `warehouse/models/gold/_pig_midas.yml` | GP-116, GP-117, GP-118, GP-274 |
| `warehouse/models/gold/_pkw.yml` | GP-119, GP-275 |
| `warehouse/models/gold/_policja_statistics.yml` | GP-276 |
| `warehouse/models/gold/_pse_reports.yml` | GP-278 |
| `warehouse/models/gold/_pzh_epimeld.yml` | GP-280 |
| `warehouse/models/gold/_radon.yml` | GP-139, GP-140, GP-281 |
| `warehouse/models/gold/_rpwdl.yml` | GP-282 |
| `warehouse/models/gold/_rspo.yml` | GP-141, GP-283 |
| `warehouse/models/gold/_sdds_calendar.yml` | GP-142, GP-284 |
| `warehouse/models/gold/_sejm.yml` | GP-111, GP-112, GP-113, GP-114, GP-285 |
| `warehouse/models/gold/_senat.yml` | GP-154, GP-155, GP-286 |
| `warehouse/models/gold/_sw_statistics.yml` | GP-287 |
| `warehouse/models/gold/_ted_notices.yml` | GP-156, GP-288 |
| `warehouse/models/gold/_ulc_airports.yml` | GP-289 |
| `warehouse/models/gold/_un_sdg.yml` | GP-290 |
| `warehouse/models/gold/_undata.yml` | GP-293 |
| `warehouse/models/gold/_undp_hdr.yml` | GP-294 |
| `warehouse/models/gold/_unece.yml` | GP-295 |
| `warehouse/models/gold/_uokik_decisions.yml` | GP-170, GP-298 |
| `warehouse/models/gold/_uprp_statistics.yml` | GP-299 |
| `warehouse/models/gold/_ure_prices.yml` | GP-300 |
| `warehouse/models/gold/_uzp_bzp.yml` | GP-171, GP-301 |
| `warehouse/models/gold/_wikidata.yml` | GP-99 |
| `warehouse/models/gold/_wipo_ip_stats.yml` | GP-305 |
| `warehouse/models/gold/_wody_polskie_apgw.yml` | GP-172, GP-173, GP-174, GP-306 |
| `warehouse/models/gold/_world_bank_es.yml` | GP-308 |
| `warehouse/models/gold/_world_bank_ids.yml` | GP-227 |
| `warehouse/models/gold/_wto_stats.yml` | GP-310 |
| `warehouse/models/gold/_xbrl_filings.yml` | GP-40, GP-41, GP-42, GP-311 |
| `warehouse/models/gold/_zus_yearbook.yml` | GP-313 |
| `warehouse/models/gold/bridge_kpi_measure.sql` | GP-33 |
| `warehouse/models/gold/cez_medicinal_product.sql` | GP-34 |
| `warehouse/models/gold/cez_pharmacy.sql` | GP-35 |
| `warehouse/models/gold/cez_wholesaler.sql` | GP-36 |
| `warehouse/models/gold/company_uk_poland_origin.sql` | GP-37 |
| `warehouse/models/gold/dim_dataset.sql` | GP-16, GP-38 |
| `warehouse/models/gold/dim_dataset.yml` | GP-38 |
| `warehouse/models/gold/dim_dimension.sql` | GP-16, GP-39 |
| `warehouse/models/gold/dim_dimension.yml` | GP-39 |
| `warehouse/models/gold/esef_filing.sql` | GP-40 |
| `warehouse/models/gold/esef_financial_fact.sql` | GP-41 |
| `warehouse/models/gold/esef_issuer.sql` | GP-42 |
| `warehouse/models/gold/facts/_facts.yml` | GP-43, GP-44, GP-45, GP-46, GP-47, GP-48, GP-49, GP-50 … |
| `warehouse/models/gold/facts/fact_education_annual.sql` | GP-43 |
| `warehouse/models/gold/facts/fact_education_daily.sql` | GP-44 |
| `warehouse/models/gold/facts/fact_energy_environment_annual.sql` | GP-45 |
| `warehouse/models/gold/facts/fact_energy_environment_daily.sql` | GP-46 |
| `warehouse/models/gold/facts/fact_energy_environment_monthly.sql` | GP-47 |
| `warehouse/models/gold/facts/fact_energy_environment_quarterly.sql` | GP-48 |
| `warehouse/models/gold/facts/fact_enterprises_annual.sql` | GP-49 |
| `warehouse/models/gold/facts/fact_enterprises_daily.sql` | GP-50 |
| `warehouse/models/gold/facts/fact_enterprises_monthly.sql` | GP-51 |
| `warehouse/models/gold/facts/fact_enterprises_quarterly.sql` | GP-52 |
| `warehouse/models/gold/facts/fact_external_financial_annual.sql` | GP-53 |
| `warehouse/models/gold/facts/fact_external_financial_daily.sql` | GP-54 |
| `warehouse/models/gold/facts/fact_external_financial_monthly.sql` | GP-55 |
| `warehouse/models/gold/facts/fact_external_financial_quarterly.sql` | GP-56 |
| `warehouse/models/gold/facts/fact_governance_annual.sql` | GP-57 |
| `warehouse/models/gold/facts/fact_governance_daily.sql` | GP-58 |
| `warehouse/models/gold/facts/fact_governance_monthly.sql` | GP-59 |
| `warehouse/models/gold/facts/fact_health_annual.sql` | GP-60 |
| `warehouse/models/gold/facts/fact_health_daily.sql` | GP-61 |
| `warehouse/models/gold/facts/fact_health_monthly.sql` | GP-62 |
| `warehouse/models/gold/facts/fact_health_weekly.sql` | GP-63 |
| `warehouse/models/gold/facts/fact_housing_territory_annual.sql` | GP-64 |
| `warehouse/models/gold/facts/fact_housing_territory_daily.sql` | GP-65 |
| `warehouse/models/gold/facts/fact_housing_territory_monthly.sql` | GP-66 |
| `warehouse/models/gold/facts/fact_housing_territory_quarterly.sql` | GP-67 |
| `warehouse/models/gold/facts/fact_labour_market_annual.sql` | GP-68 |
| `warehouse/models/gold/facts/fact_labour_market_monthly.sql` | GP-69 |
| `warehouse/models/gold/facts/fact_labour_market_quarterly.sql` | GP-70 |
| `warehouse/models/gold/facts/fact_labour_market_semiannual.sql` | GP-71 |
| `warehouse/models/gold/facts/fact_living_conditions_annual.sql` | GP-72 |
| `warehouse/models/gold/facts/fact_living_conditions_monthly.sql` | GP-73 |
| `warehouse/models/gold/facts/fact_living_conditions_quarterly.sql` | GP-74 |
| `warehouse/models/gold/facts/fact_national_accounts_annual.sql` | GP-75 |
| `warehouse/models/gold/facts/fact_national_accounts_quarterly.sql` | GP-76 |
| `warehouse/models/gold/facts/fact_population_annual.sql` | GP-77 |
| `warehouse/models/gold/facts/fact_population_monthly.sql` | GP-78 |
| `warehouse/models/gold/facts/fact_population_quarterly.sql` | GP-79 |
| `warehouse/models/gold/facts/fact_population_weekly.sql` | GP-80 |
| `warehouse/models/gold/facts/fact_prices_annual.sql` | GP-81 |
| `warehouse/models/gold/facts/fact_prices_monthly.sql` | GP-82 |
| `warehouse/models/gold/facts/fact_prices_quarterly.sql` | GP-83 |
| `warehouse/models/gold/facts/fact_prices_semiannual.sql` | GP-84 |
| `warehouse/models/gold/facts/fact_public_finance_annual.sql` | GP-85 |
| `warehouse/models/gold/facts/fact_public_finance_monthly.sql` | GP-86 |
| `warehouse/models/gold/facts/fact_public_finance_quarterly.sql` | GP-87 |
| `warehouse/models/gold/facts/fact_society_annual.sql` | GP-88 |
| `warehouse/models/gold/facts/fact_society_daily.sql` | GP-89 |
| `warehouse/models/gold/facts/fact_transport_digital_annual.sql` | GP-90 |
| `warehouse/models/gold/facts/fact_transport_digital_daily.sql` | GP-91 |
| `warehouse/models/gold/facts/fact_transport_digital_monthly.sql` | GP-92 |
| `warehouse/models/gold/facts/fact_transport_digital_quarterly.sql` | GP-93 |
| `warehouse/models/gold/filing_gpw_ebi.sql` | GP-94 |
| `warehouse/models/gold/filing_knf_espi.sql` | GP-95 |
| `warehouse/models/gold/gddkia_mop_rest_area.sql` | GP-96 |
| `warehouse/models/gold/geo_neighbour.sql` | GP-97 |
| `warehouse/models/gold/geo_unit.sql` | GP-98 |
| `warehouse/models/gold/geo_unit_wikidata.sql` | GP-99 |
| `warehouse/models/gold/government_drafts.sql` | GP-100 |
| `warehouse/models/gold/institution_openalex.sql` | GP-101 |
| `warehouse/models/gold/knf_supervised_entity.sql` | GP-102 |
| `warehouse/models/gold/knf_warning.sql` | GP-103 |
| `warehouse/models/gold/kpi_dimension.sql` | GP-16, GP-104 |
| `warehouse/models/gold/kpi_dimension.yml` | GP-104 |
| `warehouse/models/gold/krs_entity.sql` | GP-105 |
| `warehouse/models/gold/legal_acts.sql` | GP-106 |
| `warehouse/models/gold/nfz_contracts_agreement.sql` | GP-107 |
| `warehouse/models/gold/nfz_contracts_provider.sql` | GP-108 |
| `warehouse/models/gold/nid_monument_register.sql` | GP-109 |
| `warehouse/models/gold/open_data_datasets_pl.sql` | GP-110 |
| `warehouse/models/gold/parliament_sejm_mps.sql` | GP-111 |
| `warehouse/models/gold/parliament_sejm_prints.sql` | GP-112 |
| `warehouse/models/gold/parliament_sejm_sitting_days.sql` | GP-113 |
| `warehouse/models/gold/parliament_sejm_votings.sql` | GP-114 |
| `warehouse/models/gold/pig_borehole.sql` | GP-115 |
| `warehouse/models/gold/pig_midas_deposit.sql` | GP-116 |
| `warehouse/models/gold/pig_midas_mining_area.sql` | GP-117 |
| `warehouse/models/gold/pig_midas_mining_terrain.sql` | GP-118 |
| `warehouse/models/gold/pkw_elections.sql` | GP-119 |
| `warehouse/models/gold/poc_dim_age.sql` | GP-120 |
| `warehouse/models/gold/poc_dim_breakdown.sql` | GP-121 |
| `warehouse/models/gold/poc_dim_breakdown_member.sql` | GP-122 |
| `warehouse/models/gold/poc_dim_breakdown_slot.sql` | GP-123 |
| `warehouse/models/gold/poc_dim_calendar.sql` | GP-124 |
| `warehouse/models/gold/poc_dim_concept.sql` | GP-125 |
| `warehouse/models/gold/poc_dim_frequency.sql` | GP-126 |
| `warehouse/models/gold/poc_dim_geography.sql` | GP-127 |
| `warehouse/models/gold/poc_dim_indicator.sql` | GP-128 |
| `warehouse/models/gold/poc_dim_measure.sql` | GP-16, GP-129 |
| `warehouse/models/gold/poc_dim_observation_status.sql` | GP-130 |
| `warehouse/models/gold/poc_dim_protected_area.sql` | GP-131 |
| `warehouse/models/gold/poc_dim_series.sql` | GP-132 |
| `warehouse/models/gold/poc_dim_sex.sql` | GP-133 |
| `warehouse/models/gold/poc_dim_source.sql` | GP-134 |
| `warehouse/models/gold/poc_dim_unit.sql` | GP-135 |
| `warehouse/models/gold/poc_measure_catalog.sql` | GP-136 |
| `warehouse/models/gold/poc_measure_dimensions.sql` | GP-137 |
| `warehouse/models/gold/prng_object.sql` | GP-138 |
| `warehouse/models/gold/radon_institution.sql` | GP-139 |
| `warehouse/models/gold/radon_study_programme.sql` | GP-140 |
| `warehouse/models/gold/rspo_institution.sql` | GP-141 |
| `warehouse/models/gold/sdds_release.sql` | GP-142 |
| `warehouse/models/gold/seed_rows/_seed_rows.yml` | GP-143, GP-144, GP-145, GP-146, GP-147, GP-148, GP-149, GP-150 … |
| `warehouse/models/gold/seed_rows/indicator_additivity.sql` | GP-143 |
| `warehouse/models/gold/seed_rows/indicator_subject.sql` | GP-144 |
| `warehouse/models/gold/seed_rows/kpi.sql` | GP-145 |
| `warehouse/models/gold/seed_rows/kpi_measure.sql` | GP-146 |
| `warehouse/models/gold/seed_rows/kpi_v2_map.sql` | GP-147 |
| `warehouse/models/gold/seed_rows/licence.sql` | GP-148 |
| `warehouse/models/gold/seed_rows/measure_name.sql` | GP-149 |
| `warehouse/models/gold/seed_rows/source.sql` | GP-150 |
| `warehouse/models/gold/seed_rows/unit.sql` | GP-151 |
| `warehouse/models/gold/seed_rows/unit_decimals.sql` | GP-152 |
| `warehouse/models/gold/seed_rows/unit_map.sql` | GP-153 |
| `warehouse/models/gold/senate_sitting_days.sql` | GP-154 |
| `warehouse/models/gold/senate_votes.sql` | GP-155 |
| `warehouse/models/gold/ted_notice.sql` | GP-156 |
| `warehouse/models/gold/teryt_locality.sql` | GP-157 |
| `warehouse/models/gold/topics/_topics.yml` | GP-158, GP-159, GP-160, GP-161 |
| `warehouse/models/gold/topics/topic_daily.sql` | GP-158 |
| `warehouse/models/gold/topics/topic_matches.sql` | GP-159 |
| `warehouse/models/gold/topics/topic_quality.sql` | GP-160 |
| `warehouse/models/gold/topics/topic_rank.sql` | GP-161 |
| `warehouse/models/gold/transit_routes_gtfs_gdansk.sql` | GP-162 |
| `warehouse/models/gold/transit_routes_gtfs_krakow.sql` | GP-163 |
| `warehouse/models/gold/transit_routes_gtfs_poznan.sql` | GP-164 |
| `warehouse/models/gold/transit_routes_gtfs_wroclaw.sql` | GP-165 |
| `warehouse/models/gold/transit_stops_gtfs_gdansk.sql` | GP-166 |
| `warehouse/models/gold/transit_stops_gtfs_krakow.sql` | GP-167 |
| `warehouse/models/gold/transit_stops_gtfs_poznan.sql` | GP-168 |
| `warehouse/models/gold/transit_stops_gtfs_wroclaw.sql` | GP-169 |
| `warehouse/models/gold/uokik_decision.sql` | GP-170 |
| `warehouse/models/gold/uzp_bzp_notice.sql` | GP-171 |
| `warehouse/models/gold/wody_polskie_apgw_groundwater_body.sql` | GP-172 |
| `warehouse/models/gold/wody_polskie_apgw_planning_unit.sql` | GP-173 |
| `warehouse/models/gold/wody_polskie_apgw_surface_water_body.sql` | GP-174 |
| `warehouse/models/gold_stage/poc_build_arimr_payments.sql` | GP-175 |
| `warehouse/models/gold_stage/poc_build_barometr_zawodow.sql` | GP-176 |
| `warehouse/models/gold_stage/poc_build_bdl.sql` | GP-177 |
| `warehouse/models/gold_stage/poc_build_bis.sql` | GP-178 |
| `warehouse/models/gold_stage/poc_build_cckp_era5.sql` | GP-179 |
| `warehouse/models/gold_stage/poc_build_ceidg.sql` | GP-180 |
| `warehouse/models/gold_stage/poc_build_cepik.sql` | GP-181 |
| `warehouse/models/gold_stage/poc_build_cez_care_reports.sql` | GP-182 |
| `warehouse/models/gold_stage/poc_build_cez_open_data.sql` | GP-183 |
| `warehouse/models/gold_stage/poc_build_cez_registers.sql` | GP-184 |
| `warehouse/models/gold_stage/poc_build_check.sql` | GP-185 |
| `warehouse/models/gold_stage/poc_build_cie_sio.sql` | GP-186 |
| `warehouse/models/gold_stage/poc_build_companies_house.sql` | GP-187 |
| `warehouse/models/gold_stage/poc_build_crossref.sql` | GP-188 |
| `warehouse/models/gold_stage/poc_build_dane_gov_pl.sql` | GP-189 |
| `warehouse/models/gold_stage/poc_build_dbw.sql` | GP-190 |
| `warehouse/models/gold_stage/poc_build_ecb.sql` | GP-191 |
| `warehouse/models/gold_stage/poc_build_eea.sql` | GP-192 |
| `warehouse/models/gold_stage/poc_build_eli_pl.sql` | GP-193 |
| `warehouse/models/gold_stage/poc_build_entsog.sql` | GP-194 |
| `warehouse/models/gold_stage/poc_build_epo_statistics.sql` | GP-195 |
| `warehouse/models/gold_stage/poc_build_eurostat.sql` | GP-196 |
| `warehouse/models/gold_stage/poc_build_faostat.sql` | GP-197 |
| `warehouse/models/gold_stage/poc_build_findex.sql` | GP-198 |
| `warehouse/models/gold_stage/poc_build_gddkia_gpr.sql` | GP-199 |
| `warehouse/models/gold_stage/poc_build_gddkia_mop.sql` | GP-200 |
| `warehouse/models/gold_stage/poc_build_gios_air_quality.sql` | GP-201 |
| `warehouse/models/gold_stage/poc_build_gios_groundwater.sql` | GP-202 |
| `warehouse/models/gold_stage/poc_build_gios_surface_water.sql` | GP-203 |
| `warehouse/models/gold_stage/poc_build_gis_sanitary.sql` | GP-204 |
| `warehouse/models/gold_stage/poc_build_gleif.sql` | GP-205 |
| `warehouse/models/gold_stage/poc_build_gpw_ebi.sql` | GP-206 |
| `warehouse/models/gold_stage/poc_build_gtfs_gdansk.sql` | GP-207 |
| `warehouse/models/gold_stage/poc_build_gtfs_krakow.sql` | GP-208 |
| `warehouse/models/gold_stage/poc_build_gtfs_poznan.sql` | GP-209 |
| `warehouse/models/gold_stage/poc_build_gtfs_wroclaw.sql` | GP-210 |
| `warehouse/models/gold_stage/poc_build_gugik_bdot10k.sql` | GP-211 |
| `warehouse/models/gold_stage/poc_build_gugik_egib.sql` | GP-212 |
| `warehouse/models/gold_stage/poc_build_gugik_nmt.sql` | GP-213 |
| `warehouse/models/gold_stage/poc_build_gugik_orto.sql` | GP-214 |
| `warehouse/models/gold_stage/poc_build_gugik_prng.sql` | GP-215 |
| `warehouse/models/gold_stage/poc_build_gunb_rwdz.sql` | GP-216 |
| `warehouse/models/gold_stage/poc_build_gus_culture.sql` | GP-217 |
| `warehouse/models/gold_stage/poc_build_gus_culture_participation.sql` | GP-218 |
| `warehouse/models/gold_stage/poc_build_gus_exam_results.sql` | GP-219 |
| `warehouse/models/gold_stage/poc_build_gus_health.sql` | GP-220 |
| `warehouse/models/gold_stage/poc_build_gus_nsp2021.sql` | GP-221 |
| `warehouse/models/gold_stage/poc_build_gus_psr2020.sql` | GP-222 |
| `warehouse/models/gold_stage/poc_build_gus_strateg.sql` | GP-223 |
| `warehouse/models/gold_stage/poc_build_gus_teryt.sql` | GP-224 |
| `warehouse/models/gold_stage/poc_build_gus_tourism.sql` | GP-225 |
| `warehouse/models/gold_stage/poc_build_icp.sql` | GP-226 |
| `warehouse/models/gold_stage/poc_build_ids.sql` | GP-227 |
| `warehouse/models/gold_stage/poc_build_ilostat.sql` | GP-228 |
| `warehouse/models/gold_stage/poc_build_imgw_api.sql` | GP-229 |
| `warehouse/models/gold_stage/poc_build_imgw_archive.sql` | GP-230 |
| `warehouse/models/gold_stage/poc_build_internet_gov_broadband.sql` | GP-231 |
| `warehouse/models/gold_stage/poc_build_irena_stat.sql` | GP-232 |
| `warehouse/models/gold_stage/poc_build_itu_datahub.sql` | GP-233 |
| `warehouse/models/gold_stage/poc_build_kgpsp_interventions.sql` | GP-234 |
| `warehouse/models/gold_stage/poc_build_knf_banking.sql` | GP-235 |
| `warehouse/models/gold_stage/poc_build_knf_entities.sql` | GP-236 |
| `warehouse/models/gold_stage/poc_build_knf_espi.sql` | GP-237 |
| `warehouse/models/gold_stage/poc_build_knf_pensions.sql` | GP-238 |
| `warehouse/models/gold_stage/poc_build_knf_warnings.sql` | GP-239 |
| `warehouse/models/gold_stage/poc_build_kowr_markets.sql` | GP-240 |
| `warehouse/models/gold_stage/poc_build_kprm_work_list.sql` | GP-241 |
| `warehouse/models/gold_stage/poc_build_lasy_bdl.sql` | GP-242 |
| `warehouse/models/gold_stage/poc_build_mf_biala_lista.sql` | GP-243 |
| `warehouse/models/gold_stage/poc_build_mf_jst_budgets.sql` | GP-244 |
| `warehouse/models/gold_stage/poc_build_mrirw_zsrir.sql` | GP-245 |
| `warehouse/models/gold_stage/poc_build_mrpips_social_assistance.sql` | GP-246 |
| `warehouse/models/gold_stage/poc_build_mrpips_unemployment.sql` | GP-247 |
| `warehouse/models/gold_stage/poc_build_ms_isws.sql` | GP-248 |
| `warehouse/models/gold_stage/poc_build_ms_krs.sql` | GP-249 |
| `warehouse/models/gold_stage/poc_build_mz_health_bulletin.sql` | GP-250 |
| `warehouse/models/gold_stage/poc_build_nbp.sql` | GP-251 |
| `warehouse/models/gold_stage/poc_build_nbp_banking.sql` | GP-252 |
| `warehouse/models/gold_stage/poc_build_nbp_bop.sql` | GP-253 |
| `warehouse/models/gold_stage/poc_build_nbp_financial.sql` | GP-254 |
| `warehouse/models/gold_stage/poc_build_nbp_interest_rates.sql` | GP-255 |
| `warehouse/models/gold_stage/poc_build_nbp_markets.sql` | GP-256 |
| `warehouse/models/gold_stage/poc_build_nbp_monetary.sql` | GP-257 |
| `warehouse/models/gold_stage/poc_build_nbp_monetary_policy.sql` | GP-258 |
| `warehouse/models/gold_stage/poc_build_nbp_payments.sql` | GP-259 |
| `warehouse/models/gold_stage/poc_build_nbp_prices.sql` | GP-260 |
| `warehouse/models/gold_stage/poc_build_nbp_reserves.sql` | GP-261 |
| `warehouse/models/gold_stage/poc_build_nfz_contracts.sql` | GP-262 |
| `warehouse/models/gold_stage/poc_build_nfz_pharmacy_refunds.sql` | GP-263 |
| `warehouse/models/gold_stage/poc_build_nfz_services.sql` | GP-264 |
| `warehouse/models/gold_stage/poc_build_nfz_waiting_times.sql` | GP-265 |
| `warehouse/models/gold_stage/poc_build_nid_monuments.sql` | GP-266 |
| `warehouse/models/gold_stage/poc_build_oecd.sql` | GP-267 |
| `warehouse/models/gold_stage/poc_build_openalex.sql` | GP-268 |
| `warehouse/models/gold_stage/poc_build_opendata_org.sql` | GP-269 |
| `warehouse/models/gold_stage/poc_build_osm_poland.sql` | GP-270 |
| `warehouse/models/gold_stage/poc_build_otomoto.sql` | GP-271 |
| `warehouse/models/gold_stage/poc_build_owid.sql` | GP-272 |
| `warehouse/models/gold_stage/poc_build_pig_boreholes.sql` | GP-273 |
| `warehouse/models/gold_stage/poc_build_pig_midas.sql` | GP-274 |
| `warehouse/models/gold_stage/poc_build_pkw.sql` | GP-275 |
| `warehouse/models/gold_stage/poc_build_policja_statistics.sql` | GP-276 |
| `warehouse/models/gold_stage/poc_build_prg.sql` | GP-277 |
| `warehouse/models/gold_stage/poc_build_pse_reports.sql` | GP-278 |
| `warehouse/models/gold_stage/poc_build_public_finance.sql` | GP-279 |
| `warehouse/models/gold_stage/poc_build_pzh_epimeld.sql` | GP-280 |
| `warehouse/models/gold_stage/poc_build_radon.sql` | GP-281 |
| `warehouse/models/gold_stage/poc_build_rpwdl.sql` | GP-282 |
| `warehouse/models/gold_stage/poc_build_rspo.sql` | GP-283 |
| `warehouse/models/gold_stage/poc_build_sdds_calendar.sql` | GP-284 |
| `warehouse/models/gold_stage/poc_build_sejm.sql` | GP-285 |
| `warehouse/models/gold_stage/poc_build_senat.sql` | GP-286 |
| `warehouse/models/gold_stage/poc_build_sw_statistics.sql` | GP-287 |
| `warehouse/models/gold_stage/poc_build_ted_notices.sql` | GP-288 |
| `warehouse/models/gold_stage/poc_build_ulc_airports.sql` | GP-289 |
| `warehouse/models/gold_stage/poc_build_un_sdg.sql` | GP-290 |
| `warehouse/models/gold_stage/poc_build_un_wpp.sql` | GP-291 |
| `warehouse/models/gold_stage/poc_build_unctad.sql` | GP-292 |
| `warehouse/models/gold_stage/poc_build_undata.sql` | GP-293 |
| `warehouse/models/gold_stage/poc_build_undp_hdr.sql` | GP-294 |
| `warehouse/models/gold_stage/poc_build_unece.sql` | GP-295 |
| `warehouse/models/gold_stage/poc_build_unesco_uis.sql` | GP-296 |
| `warehouse/models/gold_stage/poc_build_unhcr.sql` | GP-297 |
| `warehouse/models/gold_stage/poc_build_uokik_decisions.sql` | GP-298 |
| `warehouse/models/gold_stage/poc_build_uprp_statistics.sql` | GP-299 |
| `warehouse/models/gold_stage/poc_build_ure_prices.sql` | GP-300 |
| `warehouse/models/gold_stage/poc_build_uzp_bzp.sql` | GP-301 |
| `warehouse/models/gold_stage/poc_build_wdi.sql` | GP-302 |
| `warehouse/models/gold_stage/poc_build_wgi.sql` | GP-303 |
| `warehouse/models/gold_stage/poc_build_who.sql` | GP-304 |
| `warehouse/models/gold_stage/poc_build_wipo_ip_stats.sql` | GP-305 |
| `warehouse/models/gold_stage/poc_build_wody_polskie_apgw.sql` | GP-306 |
| `warehouse/models/gold_stage/poc_build_world_bank_edstats.sql` | GP-307 |
| `warehouse/models/gold_stage/poc_build_world_bank_es.sql` | GP-308 |
| `warehouse/models/gold_stage/poc_build_world_bank_gem.sql` | GP-309 |
| `warehouse/models/gold_stage/poc_build_wto_stats.sql` | GP-310 |
| `warehouse/models/gold_stage/poc_build_xbrl_filings.sql` | GP-311 |
| `warehouse/models/gold_stage/poc_build_zus_psz.sql` | GP-312 |
| `warehouse/models/gold_stage/poc_build_zus_yearbook.sql` | GP-313 |
| `warehouse/models/gold_stage/poc_gios_air_verified.sql` | GP-314 |
| `warehouse/models/gold_stage/poc_grain_check.sql` | GP-315 |
| `warehouse/models/gold_stage/poc_map_geography.sql` | GP-316 |
| `warehouse/models/gold_stage/poc_prg_address_counts.sql` | GP-317 |
| `warehouse/models/gold_stage/poc_src_dbw.py` | GP-318 |
| `warehouse/models/gold_stage/poc_src_dbw_dictionary.py` | GP-319 |
| `warehouse/models/gold_stage/poc_src_eurostat.py` | GP-320 |
| `warehouse/models/gold_stage/seed_rows/_seed_rows.yml` | GP-321, GP-322 |
| `warehouse/models/gold_stage/seed_rows/map_age.sql` | GP-321 |
| `warehouse/models/gold_stage/seed_rows/map_sex.sql` | GP-322 |
| `warehouse/entity/gold_bis_build.sql` | GP-323 |
| `warehouse/entity/gold_breakdown.sql` | GP-324 |
| `warehouse/entity/gold_breakdown_combinations.sql` | GP-325 |
| `warehouse/entity/gold_breakdown_labels.sql` | GP-326 |
| `warehouse/entity/gold_breakdown_member.sql` | GP-327 |
| `warehouse/entity/gold_breakdown_slot.sql` | GP-328 |
| `warehouse/entity/gold_cez_ari_build.sql` | GP-329 |
| `warehouse/entity/gold_cez_care_reports_build.sql` | GP-330 |
| `warehouse/entity/gold_curated_combinations.sql` | GP-331 |
| `warehouse/entity/gold_ecb_build.sql` | GP-332 |
| `warehouse/entity/gold_eea_build.sql` | GP-333 |
| `warehouse/entity/gold_entsog_build.sql` | GP-334 |
| `warehouse/entity/gold_eurostat_breakdown_labels.sql` | GP-335 |
| `warehouse/entity/gold_eurostat_build.sql` | GP-336 |
| `warehouse/entity/gold_eurostat_dimension_sets.sql` | GP-337 |
| `warehouse/entity/gold_eurostat_measure_names.sql` | GP-338 |
| `warehouse/entity/gold_faostat_build.sql` | GP-339 |
| `warehouse/entity/gold_gddkia_gpr_build.sql` | GP-340 |
| `warehouse/entity/gold_gdelt_build.sql` | GP-341 |
| `warehouse/entity/gold_geography.sql` | GP-342 |
| `warehouse/entity/gold_gus_bdl_build.sql` | GP-343 |
| `warehouse/entity/gold_gus_bdl_cells.sql` | GP-344 |
| `warehouse/entity/gold_gus_bdl_labels.sql` | GP-345 |
| `warehouse/entity/gold_gus_bdl_map.sql` | GP-346 |
| `warehouse/entity/gold_gus_bdl_not_loaded.sql` | GP-347 |
| `warehouse/entity/gold_gus_bdl_signs.sql` | GP-348 |
| `warehouse/entity/gold_gus_bdl_units.sql` | GP-349 |
| `warehouse/entity/gold_gus_dbw_areas.sql` | GP-350 |
| `warehouse/entity/gold_gus_dbw_breakdown_labels.sql` | GP-351 |
| `warehouse/entity/gold_gus_dbw_build.sql` | GP-352 |
| `warehouse/entity/gold_gus_dbw_labels.sql` | GP-353 |
| `warehouse/entity/gold_gus_dbw_not_loaded.sql` | GP-354 |
| `warehouse/entity/gold_gus_dbw_periods.sql` | GP-355 |
| `warehouse/entity/gold_gus_dbw_shape.sql` | GP-356 |
| `warehouse/entity/gold_gus_dbw_twins.sql` | GP-357 |
| `warehouse/entity/gold_gus_psr2020_build.sql` | GP-358 |
| `warehouse/entity/gold_ilostat_build.sql` | GP-359 |
| `warehouse/entity/gold_iso3166_numeric.sql` | GP-360 |
| `warehouse/entity/gold_kgpsp_interventions_build.sql` | GP-361 |
| `warehouse/entity/gold_knf_banking_build.sql` | GP-362 |
| `warehouse/entity/gold_kowr_markets_build.sql` | GP-363 |
| `warehouse/entity/gold_kowr_markets_build_eu.sql` | GP-364 |
| `warehouse/entity/gold_kowr_markets_build_exchange.sql` | GP-365 |
| `warehouse/entity/gold_measure_assignment.sql` | GP-366 |
| `warehouse/entity/gold_measures.sql` | GP-367 |
| `warehouse/entity/gold_mf_jst_budgets_build.sql` | GP-368 |
| `warehouse/entity/gold_mf_public_debt_build.sql` | GP-369 |
| `warehouse/entity/gold_mf_state_budget_build.sql` | GP-370 |
| `warehouse/entity/gold_mf_treasury_debt_build.sql` | GP-371 |
| `warehouse/entity/gold_nbp_bop_build.sql` | GP-372 |
| `warehouse/entity/gold_nbp_bop_services_build.sql` | GP-373 |
| `warehouse/entity/gold_nbp_build.sql` | GP-374 |
| `warehouse/entity/gold_nbp_build_gold_fixings.sql` | GP-375 |
| `warehouse/entity/gold_nbp_monetary_build.sql` | GP-376 |
| `warehouse/entity/gold_nfz_services_build.sql` | GP-377 |
| `warehouse/entity/gold_nfz_waiting_times_build.sql` | GP-378 |
| `warehouse/entity/gold_observations.sql` | GP-379 |
| `warehouse/entity/gold_oecd_build.sql` | GP-380 |
| `warehouse/entity/gold_owid_build.sql` | GP-381 |
| `warehouse/entity/gold_pkw_build.sql` | GP-382 |
| `warehouse/entity/gold_series.sql` | GP-383 |
| `warehouse/entity/gold_un_wpp_build.sql` | GP-384 |
| `warehouse/entity/gold_unctad_build.sql` | GP-385 |
| `warehouse/entity/gold_undata_build.sql` | GP-386 |
| `warehouse/entity/gold_undata_map.sql` | GP-387 |
| `warehouse/entity/gold_undp_hdr_build.sql` | GP-388 |
| `warehouse/entity/gold_unece_build.sql` | GP-389 |
| `warehouse/entity/gold_unesco_uis_build.sql` | GP-390 |
| `warehouse/entity/gold_who_build.sql` | GP-391 |
| `warehouse/entity/gold_who_map.sql` | GP-392 |
| `warehouse/entity/gold_wikimedia_pageviews_build.sql` | GP-393 |
| `warehouse/entity/gold_wipo_ip_stats_build.sql` | GP-394 |
| `warehouse/entity/gold_world_bank_edstats_build.sql` | GP-395 |
| `warehouse/entity/gold_world_bank_es_build.sql` | GP-396 |
| `warehouse/entity/gold_world_bank_findex_build.sql` | GP-397 |
| `warehouse/entity/gold_world_bank_gem_build.sql` | GP-398 |
| `warehouse/entity/gold_world_bank_icp_build.sql` | GP-399 |
| `warehouse/entity/gold_world_bank_ids_build.sql` | GP-400 |
| `warehouse/entity/gold_world_bank_wdi_build.sql` | GP-401 |
| `warehouse/entity/gold_world_bank_wgi_build.sql` | GP-402 |
| `warehouse/entity/gold_wto_stats_build.sql` | GP-403 |
| `warehouse/observations.py` | GP-07, GP-08, GP-09, GP-11 |
| `warehouse/facts.py` | GP-10, GP-11 |
| `warehouse/kpi.py` | GP-18 |
| `warehouse/semantic.py` | GP-17 |
| `warehouse/publish.py` | GP-19, GP-20, GP-21, GP-22, GP-23, GP-27 |
| `warehouse/publish_v2.py` | GP-24, GP-25 |
| `warehouse/catalog.py` | GP-26, GP-27 |
| `warehouse/published` | GP-21, GP-22 |
| `warehouse/semantic_models` | GP-17 |
| `ops/measure_names.py` | GP-28 |
| `ops/repo_check.py` | GP-15 |
| `ops/gold_shape.yaml` | GP-15 |
| `warehouse/macros/materializations/gold_external.sql` | GP-12 |
| `warehouse/macros/source_registration.sql` | GP-13 |
| `warehouse/macros/poc_blocks.sql` | GP-13 |
| `warehouse/macros/poc_keys.sql` | GP-14 |
| `warehouse/macros/poc_breakdown.sql` | GP-14 |
| `warehouse/macros/poc_metrics.sql` | GP-18 |
| `warehouse/macros/topics.sql` | GP-23 |

Not covered by any requirement (0): none
