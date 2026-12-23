# Shared definitions: behaviour specification

Scope: seeds, seed_rows lists, shared macros, and singular tests not tied to one table (tests tied to a table are in silver.md and gold.md).

## SH-01 Shared lists are seeds `observed`
- Given a list used by several models
- When it changes
- Then it changes in one seed file, and the build checks it

Evidence: `warehouse/seeds/`, `_seeds.yml`. Enforced by: dbt. 3 seeds are not described (`gaps.md` E1).

## SH-02 Rules of the data are tests `observed`
- Given a rule that must hold in the data
- When the models are built
- Then a test checks it, and its file says what it checks

Evidence: `warehouse/tests/`. Enforced by: the build.

## SH-03 No separate dimension registry `confirmed`
The draft dimension files were retired (owner, 22 Dec 2026, `confirmed`, #3748): `docs/model.md` and the dbt models
are the definition.

## SH-04 Source-added code lists `observed`
- Given a list in warehouse/seed_rows/<name>/
- When a source adds rows
- Then it adds its own <source>.csv with the same header; _shared.csv takes no new rows; dbt builds the folder into gold.<name>

Evidence: warehouse/seed_rows.py

## SH-05 Fingerprint covers shared code `observed`
- Given a change to macros, dbt_project.yml or requirements
- When the changed-only build plans
- Then dependent models are rebuilt; comment-only changes are ignored; a per-source macro file affects only its users

Evidence: warehouse/changed.py

## SH-06 Value range checks per source `observed`
- Given warehouse/macros/value_range/<source>.sql
- When tests run
- Then values outside the declared ranges fail the check

Evidence: warehouse/macros/value_range/

## SH-07 Country code correspondences `observed`
- Given UN M49 codes
- When international sources are mapped
- Then EU27 members map by code, never by name

Evidence: warehouse/macros/m49.sql

## SH-08 Snapshot history for latest-only sources `observed`
- Given a snapshot Gold block of GLEIF or the MF white list
- When it rebuilds
- Then held rows of kept series from earlier snapshot dates are carried over; an empty snapshot keeps all held dates

Evidence: warehouse/macros/snapshot_history.sql (#2797)

## SH-09 Seed age `observed`
- Given `warehouse/seeds/age.csv`
- When dbt seeds build
- Then `gold.age` holds the rows of the file (Age classes (Gold redesign P3, #3649; read by gold.dim_age): age_key, English and Polish name, the half-open interval [age_from, age_to) in age_unit (Y years, M months, D days; age_to empty = open-ended) and sort. The key is derived from the bounds in the CL_AGE style (Y15T64 = 15 to 64 years, Y_LT15, Y_GE65, Y15; M and D alike; tests/age_key_bounds.sql, age_bounds_unique.sql). Classes overlap; totals only through _T. Special members _T (all ages), _Z (no age dimension), _U (age unknown) and _X (not mapped) have no bounds. One row per class that a row of seed_rows/map_age/ names.)
- And columns: age_key,name_en,name_pl,age_from,age_to,age_unit,sort
- And these declared checks hold: not_null(age_key), unique(age_key), not_null(name_en), not_null(name_pl)

Evidence: warehouse/seeds/age.csv, warehouse/seeds/_seeds.yml

## SH-10 Seed dbw_area `observed`
- Given `warehouse/seeds/dbw_area.csv`
- When dbt seeds build
- Then `gold.dbw_area` holds the rows of the file (no description, gap E1)
- And columns: position_id,name,geography_key,evidence,checked_on

Evidence: warehouse/seeds/dbw_area.csv

## SH-11 Seed dimension `observed`
- Given `warehouse/seeds/dimension.csv`
- When dbt seeds build
- Then `gold.dimension` holds the rows of the file (no description, gap E1)
- And columns: dimension_key,name_en,name_pl,kind,standard

Evidence: warehouse/seeds/dimension.csv

## SH-12 Seed dimension_alias `observed`
- Given `warehouse/seeds/dimension_alias.csv`
- When dbt seeds build
- Then `gold.dimension_alias` holds the rows of the file (no description, gap E1)
- And columns: source_system,source_dimension,dimension_key
- And these declared checks hold: not_null(dimension_key), relationships(dimension_key)

Evidence: warehouse/seeds/dimension_alias.csv, warehouse/seeds/_seeds.yml

## SH-13 Seed domain `observed`
- Given `warehouse/seeds/domain.csv`
- When dbt seeds build
- Then `gold.domain` holds the rows of the file (The domain taxonomy (12 domains, their groups and subgroups; published as catalog.json `domains` and catalog/dim_domain.parquet without subject_area). subject_area (Gold redesign P4, #3668): the subject area of seeds/subject_area.csv of every group and subgroup (a subgroup has its group's; tests/domain_subject_area.sql), empty on a domain row, which can span several subject areas.)
- And columns: domain_key,level,parent_key,name_en,name_pl,csa_code,sort,subject_area
- And these declared checks hold: not_null(domain_key), unique(domain_key), relationships(subject_area)

Evidence: warehouse/seeds/domain.csv, warehouse/seeds/_seeds.yml

## SH-14 Seed fact_part `observed`
- Given `warehouse/seeds/fact_part.csv`
- When dbt seeds build
- Then `gold.fact_part` holds the rows of the file (The approved splits of a subject area into more than one fact (D55, #3674; docs/model.md "Gold structure and naming"): one row per part, the fact gold.fact_<subject_area>_<part>[_<frequency>]. reason is why the subject area splits: grain (a different grain), fact_type (a different fact type; the part's model declares its own), size (one table would exceed what one runner can write or read; the Dev trial's numbers in grain) or licence (a licence that cannot be filtered by row). grain is the part's declared grain in words; decided the date of the decision. ops/repo_check.py `gold shape` accepts a fact part only from this list. A code list, not a fact.)
- And columns: subject_area,part,reason,grain,decided
- And these declared checks hold: unique, not_null(subject_area), relationships(subject_area), not_null(part), not_null(reason), accepted_values(reason), not_null(grain), not_null(decided)

Evidence: warehouse/seeds/fact_part.csv, warehouse/seeds/_seeds.yml

## SH-15 Seed frequency `observed`
- Given `warehouse/seeds/frequency.csv`
- When dbt seeds build
- Then `gold.frequency` holds the rows of the file (no description, gap E1)
- And columns: frequency_key,name_en,name_pl,periods_per_year

Evidence: warehouse/seeds/frequency.csv

## SH-16 Seed geography_v2 `observed`
- Given `warehouse/seeds/geography_v2.csv`
- When dbt seeds build
- Then `gold.geography_v2` holds the rows of the file (Geographies of published contract v2 (docs/published.md): v2 key (ISO 3166-1 alpha-2 with Greece EL, EU27, ISO 3166-2 PL-02 … PL-32), the Gold geography keys it stands for (';' separated), names, level, EU membership and order. Gold rows of any other area stay out of v2.)
- And columns: geography_key,gold_keys,name_pl,name_en,level,eu,sort
- And these declared checks hold: not_null(geography_key), unique(geography_key), not_null(gold_keys), unique(gold_keys), not_null(level), accepted_values(level)

Evidence: warehouse/seeds/geography_v2.csv, warehouse/seeds/_seeds.yml

## SH-17 Seed kpi_member `observed`
- Given `warehouse/seeds/kpi_member.csv`
- When dbt seeds build
- Then `gold.kpi_member` holds the rows of the file (Curated breakdown members per v2 KPI (published contract v2): when a v2 key lists members of a dimension, only those members reach v2, with these names and order (e.g. eurpln = currency EUR of fx_rate).)
- And columns: v2_key,dimension_key,member_key,name_pl,name_en,sort,parent_key
- And these declared checks hold: not_null(v2_key), relationships(v2_key), not_null(dimension_key), not_null(member_key)

Evidence: warehouse/seeds/kpi_member.csv, warehouse/seeds/_seeds.yml

## SH-18 Seed news_outlet `observed`
- Given `warehouse/seeds/news_outlet.csv`
- When dbt seeds build
- Then `gold.news_outlet` holds the rows of the file (News outlets whose feeds the topics layer reads (O32, docs/topics.md): one row per outlet with its register entry (family J), display name and language; feeds per outlet in ingestion/sources/news_feeds.yaml.)
- And columns: outlet_key,register_id,name,lang,homepage,status
- And these declared checks hold: not_null(outlet_key), unique(outlet_key), not_null(register_id), unique(register_id), not_null(lang), accepted_values(lang), not_null(status), accepted_values(status)

Evidence: warehouse/seeds/news_outlet.csv, warehouse/seeds/_seeds.yml

## SH-19 Seed nuts_pl `observed`
- Given `warehouse/seeds/nuts_pl.csv`
- When dbt seeds build
- Then `gold.nuts_pl` holds the rows of the file (Every Polish NUTS code Eurostat uses (D47, docs/sources/eurostat.md): one row per code with its NUTS level, Eurostat's English name, the last NUTS version it belongs to ('current' for NUTS 2016 to 2024, which are the same for Poland) and its area. Current NUTS 1 and NUTS 2 codes keep the area of poc_nuts_pl(); the 73 current NUTS 3 codes key their podregion 'BDL:<unit id>'; every older code (NUTS 2013, 2010 and 2003, the statistical regions of 2001) and the extra-regio and not-regionalised codes have their own area 'NUTS:<code>' (built by poc_dim_geography from this seed), linked to today's areas by relation and related_keys only (same_area: the same voivodeship under an older code; within: part of the related area; union: the related areas together; extra_regio: the part of Poland outside any region; not_regionalised: Polish data not assigned to a region), never restated.)
- And columns: nuts_code,nuts_level,name_en,last_version,geography_key,relation,related_keys,evidence
- And these declared checks hold: not_null(nuts_code), unique(nuts_code), not_null(nuts_level), accepted_values(nuts_level), not_null(name_en), not_null(last_version), not_null(geography_key), not_null(relation), accepted_values(relation), not_null(evidence)

Evidence: warehouse/seeds/nuts_pl.csv, warehouse/seeds/_seeds.yml

## SH-20 Seed release_calendar `observed`
- Given `warehouse/seeds/release_calendar.csv`
- When dbt seeds build
- Then `gold.release_calendar` holds the rows of the file (no description, gap E1)
- And columns: release_at,source_key,dataset_key,kpi_key,title_pl,title_en,url
- And these declared checks hold: not_null(release_at), not_null(source_key), relationships(source_key), relationships(kpi_key)

Evidence: warehouse/seeds/release_calendar.csv, warehouse/seeds/_seeds.yml

## SH-21 Seed release_kpi `observed`
- Given `warehouse/seeds/release_kpi.csv`
- When dbt seeds build
- Then `gold.release_kpi` holds the rows of the file (Links announced releases (silver.releases) to v2 KPIs by title: publisher, RE2 pattern on the lower-case title, KPI key. Eurostat releases are also linked through their dataset codes (kpi_v2_map.dataset).)
- And columns: publisher,pattern,kpi_key,note
- And these declared checks hold: not_null(publisher), accepted_values(publisher), not_null(pattern), not_null(kpi_key), relationships(kpi_key)

Evidence: warehouse/seeds/release_kpi.csv, warehouse/seeds/_seeds.yml

## SH-22 Seed sex `observed`
- Given `warehouse/seeds/sex.csv`
- When dbt seeds build
- Then `gold.sex` holds the rows of the file (no description, gap E1)
- And columns: sex_key,name_en,name_pl,sort

Evidence: warehouse/seeds/sex.csv

## SH-23 Seed subject_area `observed`
- Given `warehouse/seeds/subject_area.csv`
- When dbt seeds build
- Then `gold.subject_area` holds the rows of the file (Subject areas of the bus matrix (Gold redesign P4, #3665 choice 2; docs/model.md "Bus matrix"): one row per subject area, with its kind (statistical: a periodic snapshot per frequency, gold.fact_<subject_area>_<frequency>; event and snapshot: the facts of P5), its fact type and names. seeds/domain.csv names the subject area of each group and subgroup; ops/repo_check.py `gold shape` accepts a Gold fact model only under a name built from this list. The frequencies of a subject come from its data, not from this seed. Row order matters: the statistical subject areas, in file order, are part of the per-block model digest (warehouse/observations.py model_digest, statistical_subjects(), not sorted), so adding, removing or reordering a statistical row rewrites every block of every per-block source; event and snapshot rows do not. Never reorder the file to tidy it.)
- And columns: subject_area,kind,fact_type,name_en,name_pl,sort
- And these declared checks hold: not_null(subject_area), unique(subject_area), not_null(kind), accepted_values(kind), not_null(fact_type), accepted_values(fact_type), not_null(name_en), not_null(name_pl)

Evidence: warehouse/seeds/subject_area.csv, warehouse/seeds/_seeds.yml

## SH-24 Seed topic `observed`
- Given `warehouse/seeds/topic.csv`
- When dbt seeds build
- Then `gold.topic` holds the rows of the file (Topics the platform ranks by attention (O32, docs/topics.md): key, names and descriptions (pl/en), parent topic, sort order and status (draft topics are matched but not ranked).)
- And columns: topic_key,name_pl,name_en,description_pl,description_en,parent_key,sort,status
- And these declared checks hold: not_null(topic_key), unique(topic_key), relationships(parent_key), not_null(status), accepted_values(status)

Evidence: warehouse/seeds/topic.csv, warehouse/seeds/_seeds.yml

## SH-25 Seed topic_keyword `observed`
- Given `warehouse/seeds/topic_keyword.csv`
- When dbt seeds build
- Then `gold.topic_keyword` holds the rows of the file (Headline dictionary per topic and language (docs/topics.md, Matching): pattern is an RE2 regular expression on the lower-case title, anchored at a word start (stems such as inflacj, st[oó]p\pL* procentow); weight 0–1; exclude cancels the row's match when it occurs (same anchoring); note explains the choice. tests/topic_seeds.sql compiles every pattern.)
- And columns: topic_key,lang,pattern,weight,exclude,note
- And these declared checks hold: not_null(topic_key), relationships(topic_key), not_null(lang), accepted_values(lang), not_null(pattern), not_null(weight)

Evidence: warehouse/seeds/topic_keyword.csv, warehouse/seeds/_seeds.yml

## SH-26 Seed topic_kpi `observed`
- Given `warehouse/seeds/topic_kpi.csv`
- When dbt seeds build
- Then `gold.topic_kpi` holds the rows of the file (KPIs (published contract v2 keys, seed kpi_v2_map) that measure each topic: role main (the KPI that answers the topic) or related. tests/topic_seeds.sql checks one row per topic and KPI.)
- And columns: topic_key,kpi_key,role
- And these declared checks hold: not_null(topic_key), relationships(topic_key), not_null(kpi_key), relationships(kpi_key), not_null(role), accepted_values(role)

Evidence: warehouse/seeds/topic_kpi.csv, warehouse/seeds/_seeds.yml

## SH-27 Seed topic_signal `observed`
- Given `warehouse/seeds/topic_signal.csv`
- When dbt seeds build
- Then `gold.topic_signal` holds the rows of the file (Attention signals per topic: gdelt_query (a GDELT DOC 2.0 API query, read by ingestion/to_landing/gdelt) and wiki_article (<lang>:<Wikipedia title>, read by ingestion/to_landing/wikimedia_pageviews). tests/topic_seeds.sql fails when an active topic has no signal.)
- And columns: topic_key,signal,value
- And these declared checks hold: not_null(topic_key), relationships(topic_key), not_null(signal), accepted_values(signal), not_null(value)

Evidence: warehouse/seeds/topic_signal.csv, warehouse/seeds/_seeds.yml

## SH-28 Code list indicator_additivity `observed`
- Given `warehouse/seed_rows/indicator_additivity/`
- When the Gold build reads it
- Then `indicator_additivity` is the union of the 39 files
- And each file has the header: source_system,measure_key_pattern,additivity,evidence
- And Declared additivity of measures (Gold redesign P2, #3633 item 8): source_system, a LIKE pattern on measure_key (empty = every measure of the source; the longest matching pattern wins, test indicator_additivity_pattern_ties), additivity and the evidence for it. Read by gold.dim_indicator.
- And these declared checks hold: unique, not_null(source_system), relationships(source_system), not_null(additivity), accepted_values(additivity), not_null(evidence)

Evidence: warehouse/seed_rows/indicator_additivity/, warehouse/models/gold/seed_rows/_seed_rows.yml

## SH-29 Code list indicator_subject `observed`
- Given `warehouse/seed_rows/indicator_subject/`
- When the Gold build reads it
- Then `indicator_subject` is the union of the 143 files
- And each file has the header: source_system,measure_key_pattern,domain_key,evidence
- And Subject-area assignment of measures (Gold redesign P4, #3665 choice 1): source_system, a LIKE pattern on measure_key (empty = every measure of the source; the longest matching pattern wins, test indicator_subject_pattern_ties), the domain_key of seeds/domain.csv (a group or subgroup row with a subject_area; test indicator_subject_domain) and the evidence for it. Read by gold.dim_indicator; the per-block writer reads the same rows for gold.<source>_measures (P4 PR 4).
- And these declared checks hold: unique, not_null(source_system), relationships(source_system), not_null(domain_key), relationships(domain_key), not_null(evidence)

Evidence: warehouse/seed_rows/indicator_subject/, warehouse/models/gold/seed_rows/_seed_rows.yml

## SH-30 Code list kpi `observed`
- Given `warehouse/seed_rows/kpi/`
- When the Gold build reads it
- Then `kpi` is the union of the 72 files
- And each file has the header: kpi_key,name_en,name_pl,unit_key,subgroup_key,frequency_default,status,definition_en,definition_pl
- And KPI concepts (names, unit, subgroup, default frequency, status, definitions), one row per kpi_key.
- And these declared checks hold: gold_grain

Evidence: warehouse/seed_rows/kpi/, warehouse/models/gold/seed_rows/_seed_rows.yml

## SH-31 Code list kpi_measure `observed`
- Given `warehouse/seed_rows/kpi_measure/`
- When the Gold build reads it
- Then `kpi_measure` is the union of the 77 files
- And each file has the header: kpi_key,source_system,measure_key_pattern,definition,priority,unit_key
- And Which source measures feed each KPI concept, with priority.
- And these declared checks hold: gold_grain

Evidence: warehouse/seed_rows/kpi_measure/, warehouse/models/gold/seed_rows/_seed_rows.yml

## SH-32 Code list kpi_v2_map `observed`
- Given `warehouse/seed_rows/kpi_v2_map/`
- When the Gold build reads it
- Then `kpi_v2_map` is the union of the 39 files
- And each file has the header: v2_key,dashboards,frequency,concept_key,source_key,dataset,measure_key_pattern,frequency_available,geographies,dimensions,aggregation,polarity,status,note
- And zohelo-bi first slice (published contract v2): one row per v2 KPI key and source that publishes it (O31), with the concept that feeds it (empty when none yet), the source measures, what the source offers, aggregation, polarity and status. tests/kpi_v2_map_keys.sql checks one row per key and source and one concept per v2 key (and the reverse).
- And these declared checks hold: not_null(v2_key), not_null(source_key), relationships(source_key), relationships(concept_key), not_null(aggregation), accepted_values(aggregation), not_null(polarity), accepted_values(polarity), not_null(status), accepted_values(status)

Evidence: warehouse/seed_rows/kpi_v2_map/, warehouse/models/gold/seed_rows/_seed_rows.yml

## SH-33 Code list licence `observed`
- Given `warehouse/seed_rows/licence/`
- When the Gold build reads it
- Then `licence` is the union of the 42 files
- And each file has the header: licence_key,name,url,attribution_text,commercial_ok,share_alike
- And Licences and attribution texts of the sources, one row per licence_key.
- And these declared checks hold: not_null(licence_key), unique(licence_key)

Evidence: warehouse/seed_rows/licence/, warehouse/models/gold/seed_rows/_seed_rows.yml

## SH-34 Code list map_age `observed`
- Given `warehouse/seed_rows/map_age/`
- When the Gold build reads it
- Then `map_age` is the union of the 7 files
- And each file has the header: source_system,source_dimension,source_code,age_key,match_type,evidence
- And Source age codes → seed age (age_key): one row per source_system, source_dimension and source_code, with match_type and evidence. Only exact rows set the conformed key (P3 PR 3 and PR 4). A code whose label states its bounds is exact; GUS's economic age groups (przedprodukcyjny, produkcyjny, mobilny, niemobilny, poprodukcyjny) and the sex-dependent classes (18-59/64) are broader, narrower or partial; durations, cohorts and class names without bounds have no row (so they are _X). Eurostat's AGE code list for the dimension `age`, the GUS DBW age dimensions of the persons counted (not the spouses', parents' or carers' age dimensions, which share a block with another age dimension, nor vehicles or ships), the GUS BDL label positions read as age (`<subgroup>:n<k>`, listed by review), and the age breakdowns of the dbt sources.
- And these declared checks hold: unique, not_null(source_system), relationships(source_system), not_null(source_dimension), not_null(source_code), not_null(age_key), not_null(match_type), accepted_values(match_type), not_null(evidence)

Evidence: warehouse/seed_rows/map_age/, warehouse/models/gold_stage/seed_rows/_seed_rows.yml

## SH-35 Code list map_sex `observed`
- Given `warehouse/seed_rows/map_sex/`
- When the Gold build reads it
- Then `map_sex` is the union of the 18 files
- And each file has the header: source_system,source_dimension,source_code,sex_key,match_type,evidence
- And Source sex codes → seed sex (sex_key): one row per source_system, source_dimension and source_code, with match_type and evidence. Only exact rows set the conformed key (P3 PR 3 and PR 4). Eurostat's full SEX code list (DIFF, the difference between males and females, has no row), the GUS DBW sex dimensions by dimension id and position id (curated dbt build_dbw by dimension name and label), the GUS BDL label positions that hold "kobiety" or "mężczyźni" (`<subgroup>:n<k>`), and the sex breakdowns of the dbt sources.
- And these declared checks hold: unique, not_null(source_system), relationships(source_system), not_null(source_dimension), not_null(source_code), not_null(sex_key), not_null(match_type), accepted_values(match_type), not_null(evidence)

Evidence: warehouse/seed_rows/map_sex/, warehouse/models/gold_stage/seed_rows/_seed_rows.yml

## SH-36 Code list measure_name `observed`
- Given `warehouse/seed_rows/measure_name/`
- When the Gold build reads it
- Then `measure_name` is the union of the 71 files
- And each file has the header: measure_key,name_pl,name_en,unclear
- And Bilingual measure names (O47): one row per measure_key of gold.dim_measure that the batch-labels.yml run named, written by its step collect (ops/measure_names.py) into the measure's source file and reviewed in that pull request. unclear marks names given for an opaque source label. Joined to dim_measure in gold.measure_catalog.
- And these declared checks hold: not_null(measure_key), unique(measure_key), relationships(measure_key), not_null(name_pl), not_null(name_en), not_null(unclear)

Evidence: warehouse/seed_rows/measure_name/, warehouse/models/gold/seed_rows/_seed_rows.yml

## SH-37 Code list source `observed`
- Given `warehouse/seed_rows/source/`
- When the Gold build reads it
- Then `source` is the union of the 99 files
- And each file has the header: source_key,register_id,name_pl,name_en,publisher,family,block_kind,provider_type,licence_key,url
- And Sources (source_key is the source_system id) with register entry, publisher, family and licence, one row per source.
- And these declared checks hold: not_null(source_key), unique(source_key), not_null(register_id), unique(register_id), relationships(licence_key)

Evidence: warehouse/seed_rows/source/, warehouse/models/gold/seed_rows/_seed_rows.yml

## SH-38 Code list unit `observed`
- Given `warehouse/seed_rows/unit/`
- When the Gold build reads it
- Then `unit` is the union of the 72 files
- And each file has the header: unit_key,symbol,name_en,name_pl,is_rate,base_unit_key,factor,symbol_en
- And Units of the KPIs (docs/playbook.md "Units", decision D33). base_unit_key and factor make the scale machine-readable: one unit is `factor` base units (exact decimal; mln_pln = 1000000 pln, ha = 10000 m2). Rates, indices and balances are their own base with factor 1; the per-cent units share the base pct.
- And these declared checks hold: not_null(unit_key), unique(unit_key), not_null(base_unit_key), relationships(base_unit_key), not_null(factor)

Evidence: warehouse/seed_rows/unit/, warehouse/models/gold/seed_rows/_seed_rows.yml

## SH-39 Code list unit_decimals `observed`
- Given `warehouse/seed_rows/unit_decimals/`
- When the Gold build reads it
- Then `unit_decimals` is the union of the 72 files
- And each file has the header: unit_key,decimals
- And Decimals to show per unit (published contract v2 catalog.json units[].decimals).
- And these declared checks hold: not_null(unit_key), unique(unit_key), relationships(unit_key), not_null(decimals)

Evidence: warehouse/seed_rows/unit_decimals/, warehouse/models/gold/seed_rows/_seed_rows.yml

## SH-40 Code list unit_map `observed`
- Given `warehouse/seed_rows/unit_map/`
- When the Gold build reads it
- Then `unit_map` is the union of the 110 files
- And each file has the header: source_system,unit_code,measure_key_pattern,unit_key
- And Source unit codes (build stage unit_code, as published) → unit.csv unit_key (D33). measure_key_pattern (a LIKE pattern, empty = every measure of the code) maps a code whose meaning depends on the measure: World Bank WDI publishes the unit only in the indicator name ("as named"), GUS BDL "-" is dimensionless; the longest matching pattern wins. A code without a row stays as published and is reported (dim_unit `mapped`, test kpi_unit_unmapped).
- And these declared checks hold: unique, not_null(source_system), not_null(unit_code), not_null(unit_key), relationships(unit_key)

Evidence: warehouse/seed_rows/unit_map/, warehouse/models/gold/seed_rows/_seed_rows.yml

## SH-41 Test age_bounds_unique `observed`
- Given the built tables
- When tests run
- Then no row breaks the rule: Seed age (Gold redesign P3, #3649): two classes with the same unit and bounds would be one class under two keys. age_key_bounds.sql derives the key from the bounds; this test names the pair when that test alone would not.

Evidence: warehouse/tests/age_bounds_unique.sql

## SH-42 Test age_key_bounds `observed`
- Given the built tables
- When tests run
- Then no row breaks the rule: Seed age (Gold redesign P3, #3649): the key of an age class is derived from its bounds, so key and bounds agree. [age_from, age_to) is half-open in age_unit (Y, M or D); age_to null = open-ended. Key: <unit>_GE<from> when open-ended, <unit>_LT<to> from 0, <unit><from> for one unit, else <unit><from>T<to - 1> (CL_AGE style: Y15T64 is 15 to 64 years). The special members _T, _Z, _U and _X have no bounds and no unit. A row here is a key that does not follow from its bounds, a class with bounds out of order, or a special member with bounds.

Evidence: warehouse/tests/age_key_bounds.sql

## SH-43 Test breakdown_text_repeated_dimension `observed`
- Given the built tables
- When tests run
- Then no row breaks the rule: Gold redesign P3 PR 3 (#3659): a breakdown text of the build stages that names one dimension twice. DuckDB's JSON-to-MAP cast in poc_breakdown_pairs() returns NULL for it instead of failing, so such a series would silently get the "none" combination (no slots, `_Z` keys, `{}` in kpi.rows); the per-block build rejects the same text. Fails on any.

Evidence: warehouse/tests/breakdown_text_repeated_dimension.sql

## SH-44 Test dim_series_measure_frequencies `observed`
- Given the built tables
- When tests run
- Then no row breaks the rule: Gold redesign P3 PR 3 (#3659, #3649): a series of gold.dim_series has one frequency, the smallest of the frequencies it stands in (poc_dim_series.sql), and measure_dimensions takes a measure's time members from gold.dim_measure.frequencies. Lists the measures whose series stand in more than one frequency (the same series_key in two frequencies of the curated feed: the Gold build stages of a frequency with a fact word, below, which warehouse/facts.py writes into the subject facts; until P4 PR 7, #3665, two of the five frequency facts), with how many series and which frequencies: dim_series shows only one frequency of those series. Warns on any. The frequencies are those with a fact word (ops/gold_shape.yaml subject_fact_frequencies, kept equal by repo_check `gold shape`): the rows warehouse/facts.py places in a subject fact.

Evidence: warehouse/tests/dim_series_measure_frequencies.sql

## SH-45 Test domain_subject_area `observed`
- Given the built tables
- When tests run
- Then no row breaks the rule: seeds/domain.csv subject_area (Gold redesign P4, #3668): every group and subgroup row names a subject area, a subgroup the same one as its group, and a domain row none (a domain can span subject areas). A row returned breaks one of these; the subject area itself is checked against seeds/subject_area.csv by a relationships test.

Evidence: warehouse/tests/domain_subject_area.sql

## SH-46 Test eurostat_nuts_pl_current `observed`
- Given the built tables
- When tests run
- Then no row breaks the rule: Seed nuts_pl (D47): a current code must keep the area the shared lists give it, and every podregion has exactly one current NUTS 3 code. Fails on a current NUTS 1 or NUTS 2 code whose key differs from poc_nuts_pl() (a voivodeship, or the NUTS area itself), a current NUTS 3 code that is not a podregion key, and a podregion key held by more than one current code (two codes on one key would put two series on one series_key and reject the block).

Evidence: warehouse/tests/eurostat_nuts_pl_current.sql

## SH-47 Test eurostat_nuts_pl_former `observed`
- Given the built tables
- When tests run
- Then no row breaks the rule: Seed nuts_pl (D47): an older code is never put on a current area. Every row that is not current keeps its own key 'NUTS:<code>', so a dataset that holds an old and a new code for the same territory keeps two series, as published.

Evidence: warehouse/tests/eurostat_nuts_pl_former.sql

## SH-48 Test fact_grain `observed`
- Given the built tables
- When tests run
- Then no row breaks the rule: Gold: the curated feed holds one row per series and period (a duplicate means two source units mapped to one area, or one series counted twice). Fails on any duplicate. The rows are those warehouse/facts.py (gold.facts) writes into the subject facts as the `curated:` blocks: every Gold build stage (poc_observations()) with its series_key, of a frequency with a fact word (below). Like the five frequency facts this test read until P4 PR 7 (#3665), it groups every frequency but the half-year together (tests/ fact_grain_semiannual.sql), so an annual row that shares series_key and date_key with a monthly or quarterly row of the same measure fails here although the two land in different subject facts: they would be one series in two frequencies (playbook pre-PR checklist line 1). gold_stage.grain_check names the source codes per block.

Evidence: warehouse/tests/fact_grain.sql

## SH-49 Test fact_grain_semiannual `observed`
- Given the built tables
- When tests run
- Then no row breaks the rule: Gold: the half-yearly rows of the curated feed hold one row per series and half-year (as tests/fact_grain.sql for the other frequencies; the Gold build stages through poc_observations(), the rows warehouse/facts.py writes).

Evidence: warehouse/tests/fact_grain_semiannual.sql

## SH-50 Test nfz_contracts_agreements_complete `observed`
- Given the built tables
- When tests run
- Then no row breaks the rule: NFZ contracts (register PLS-014): every contract year from the first year in scope (poc_nfz_contracts_first_year, 2019) up to the year before the newest landed year has agreements of each of the 16 NFZ regional branches. A year or branch missing from Landing, or rejected by Bronze, returns a row. The newest year: ..._complete_newest.sql.

Evidence: warehouse/tests/nfz_contracts_agreements_complete.sql

## SH-51 Test nfz_contracts_agreements_complete_newest `observed`
- Given the built tables
- When tests run
- Then no row breaks the rule: NFZ contracts (register PLS-014): the newest landed contract year has agreements of each of the 16 NFZ branches. Only a warning: when /available-years adds a year, a branch may have no agreement yet (a valid empty list), and a run that stops on its time budget leaves entities for the next run. Gaps in earlier years fail (nfz_contracts_agreements_complete.sql).

Evidence: warehouse/tests/nfz_contracts_agreements_complete_newest.sql

## SH-52 Test topic_seeds `observed`
- Given the built tables
- When tests run
- Then no row breaks the rule: Topic seeds (docs/topics.md): every keyword pattern and exclusion compiles as RE2 (an invalid one errors); weights lie in (0, 1]; one row per topic and KPI; every active topic has a GDELT query and a Wikipedia article (fail), and at least one keyword in Polish. Returns the offending rows.

Evidence: warehouse/tests/topic_seeds.sql

## SH-53 Macro file drop_relation.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then Iceberg tables in the R2 Data Catalog reject DROP … CASCADE ("not supported for Iceberg tables"), which dbt-duckdb issues when a model replaces its previous build. Drop without CASCADE; nothing in the catalog depends on a table through views.
- And it defines: duckdb__drop_relation

Evidence: warehouse/macros/drop_relation.sql

## SH-54 Macro file generate_alias_name.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then Table name = the model's alias on prod (the Gold v1 models drop their poc_ prefix); on any other target every model keeps its own name, because the scratch schema holds all namespaces at once and aliases could collide with Silver or other model names.
- And it defines: generate_alias_name

Evidence: warehouse/macros/generate_alias_name.sql

## SH-55 Macro file generate_schema_name.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then Namespace = the folder's schema (silver, gold) on prod; the target's scratch schema on any other target, so trial runs never touch real namespaces.
- And it defines: generate_schema_name

Evidence: warehouse/macros/generate_schema_name.sql

## SH-56 Macro file gus_grid.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then GUS national tables read by an explicit row list (bronze.<source>_cells): short tables whose rows are a fixed list of items or groups and whose columns are years, holding groups or a breakdown, such as part 1 TABL. 2 and 10 of the PSR 2020 publication "Charakterystyka gospodarstw rolnych w 2020 r." and the national tables of the "Raport z wyników" annex (#2922). The matrix reader (gus_matrix.sql) needs an English column and headings; these tables have neither, or print units inside the labels, so every row read is named in the spec and found by its label as printed, never by row position. Output: the columns of gus_matrix_values (ambiguous is always false: a label that matches two rows of one block gives the same key twice and fails the Silver unique test).
- And it defines: gus_grid_values

Evidence: warehouse/macros/gus_grid.sql

## SH-57 Macro file gus_matrix.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then GUS characteristics matrices (bronze.<source>_cells): tables whose rows are characteristics (measures) and whose columns are a breakdown, such as part 1 of the PSR 2020 publication "Charakterystyka gospodarstw rolnych w 2020 r." (TABL. 3 to 9, 11 and 12: hundreds of rows of characteristics of the holdings by area group, type of activity, economic size, farm type, sex and age of the manager). The reader of warehouse/macros/gus_tables.sql takes rows as areas or groups; this one takes rows as items, identified by their labels, never by row position. gus_matrix_values(relation, specs): one row per spec x item x column x period.
- And it defines: scope, gus_matrix_values, gus_matrix_label

Evidence: warehouse/macros/gus_matrix.sql

## SH-58 Macro file gus_tables.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then GUS publication tables (bronze.<source>_cells of ingestion/common/gus_publications.py and the census workbooks): the values of curated tables, found by their title and column headers, never by fixed cell positions, so a table that moved to another sheet, workbook or column in a later edition is still found, and a table whose title or header no longer matches yields no rows (the completeness tests and the trial counts show it). gus_table_values(relation, specs, poland_label): one row per spec x data row x value cell; poland_label is the regex (on the lower-case label without spaces) of the Poland row, default '^(polska|poland)'.
- And it defines: fails, gus_regions, gus_table_values

Evidence: warehouse/macros/gus_tables.sql

## SH-59 Macro file gold_external.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then The materialization of a Gold table that dbt never writes (Gold redesign P4, #3665 choice 8; spike P4 PR 3): a subject fact gold.fact_<subject_area>_<frequency>, whose per-block files only warehouse/observations.py (feed rule:) and warehouse/facts.py (feed curated:) write. It checks and returns: the properties declare meta table_type fact, grain and fact_type (D55); the relation exists; it holds exactly the columns of the properties file, each of the declared data type. Then one read-only statement runs, so tests, docs, lineage and the semantic layer treat the model as any other. A missing table or a column that differs fails the node; nothing is created, replaced or dropped. warehouse/changed.py never selects or records such a model (the scheduled build leaves it alone). Kept out of the sqlfluff templater (pyproject.toml exclude_macros_from_path): its jinja does not know the tag.
- And it defines: of, gold_external

Evidence: warehouse/macros/materializations/gold_external.sql

## SH-60 Macro file table.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then The `table` materialization of dbt-duckdb, with one change for the R2 Data Catalog, which bills every request: a table whose columns did not change is replaced in place (delete all and insert, one commit, about 4 requests) instead of being built under a temporary name, renamed twice and dropped (about 18). Deletes are copy-on-write, so the old files leave the table whole and no delete files pile up; a table without that property, or with other columns, is rebuilt under a temporary name as before, and gets the property.
- And it defines: of, table, same_shape_for_replace

Evidence: warehouse/macros/materializations/table.sql

## SH-61 Macro file poc_blocks.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then Gold macros every source shares: the Polish NUTS and makroregion lists of the geography dimension, the cross-source concepts, the union of the Gold blocks and its helpers. A source's own blocks and lists live in warehouse/macros/sources/<source_system>.sql (decision D34, docs/source-registration.md).
- And it defines: poc_nuts_pl, poc_woj_makroregion, poc_concepts, poc_observations, poc_block_waiting, poc_optional_ref, poc_absent_blocks, poc_series_key

Evidence: warehouse/macros/poc_blocks.sql

## SH-62 Macro file poc_breakdown.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then Source combination dimension of the dbt sources (Gold redesign P3 PR 3, #3659; docs/model.md "Source-specific dimensions on subject facts"): the CTEs that gold.dim_breakdown, dim_breakdown_slot and dim_breakdown_member read, the dbt counterpart of warehouse/entity/gold_breakdown_combinations.sql (the per-block sources, P3 PR 4) with the same key, slots and conformed keys, computed per dataset of each Gold block (`gold_block`) instead of per per-block file.
- And it defines: poc_breakdown_ctes

Evidence: warehouse/macros/poc_breakdown.sql

## SH-63 Macro file poc_incremental.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then Incremental models. Per-block Gold (#3204 PR B, decision D39): poc_dim_series and poc_dim_breakdown, _slot, _member (the five frequency facts until P4 PR 7, #3665); per-unit Silver (decision D44, strategy silver_units at the end of this file): silver.ilostat_observations. Per-block Gold models: each row carries its block model in `gold_block` (poc_observations). In the changed-only build warehouse/changed.py lists the blocks to replace (`changed_blocks`) and warehouse/build.py passes them as a dbt var; the model reads only those blocks (poc_observations(is_incremental())) and this strategy replaces them in its table.
- And it defines: poc_block_full_refresh, get_incremental_gold_blocks_sql, poc_quoted, get_incremental_silver_units_sql, poc_changed_units

Evidence: warehouse/macros/poc_incremental.sql

## SH-64 Macro file poc_keys.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then The surrogate key <dim>_sk of a Gold dimension (Gold redesign P2, #3633 item 4): a BIGINT, the first 64 bits of the md5 of '<dim>|<part 1>|<part 2>…', read as a signed integer. `parts` are SQL expressions (column names or quoted literals) joined by '|'; a NULL part is not coalesced, so the key is NULL and the column's not_null test catches it. Facts compute the key from their natural key with this macro and never join the dimension for it. The same expression is the HASH of ops/gold_keys.py.
- And it defines: catches, and, poc_sk, breakdown_text_repeated_dimension, poc_breakdown_pairs, poc_breakdown_escape, poc_breakdown_canonical, poc_breakdown_key, poc_breakdown_sk

Evidence: warehouse/macros/poc_keys.sql

## SH-65 Macro file poc_metrics.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then A value converted by pure scale (D33). For a power-of-ten ratio (every unit.csv factor today) the decimal point of the published value's shortest decimal text is moved by the ratio's exponent and the text is read back, so the result is the double nearest to the exact decimal (1035491784197.4406 US$ → 1035491.7841974406 million US$, 12.3 thousand → 12300) with the published decimals shifted by the factor and no float artefacts; any other ratio multiplies. NaN and infinite values are returned as they are.
- And it defines: decimal, poc_rescale

Evidence: warehouse/macros/poc_metrics.sql

## SH-66 Macro file reset_csv_table.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then Seeds are small code lists: every build drops and recreates the seed table instead of truncating it, so a seed that gains or loses a column (kpi_measure.unit_key, #2148) loads without a --full-refresh. dbt-duckdb's fast seed load is COPY … (HEADER TRUE), which fails when the CSV header and the existing table's columns differ.
- And it defines: duckdb__reset_csv_table

Evidence: warehouse/macros/reset_csv_table.sql

## SH-67 Macro file source_registration.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then Per-source registration of Gold (decision D34, docs/source-registration.md): a source declares its Gold block and its geography codes in its own file warehouse/macros/sources/<source_system>.sql, and the macros below find those declarations by name, so adding a source adds no line to a shared macro or model. A source file may define poc_source__<source_system>() returns {'block_model': 'poc_build_<x>'} plus either 'activated': one select of source_system, block_id, block_name, or 'blocks': [[block_id, block_name], ...] poc_geography__<source_system>() the source's CTEs for poc_map_geography: one named <source_system> (source_system, source_code, geography_key), helpers <source_system>_<x>.
- And it defines: or, every, of, does, poc_registered, poc_registrations, poc_block_models, poc_activated_blocks, poc_geography_ctes, poc_geography_union

Evidence: warehouse/macros/source_registration.sql

## SH-68 Macro file topics.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then The topics settings (warehouse/warehouse.yaml `topics:`), which warehouse/build.py passes to every build as the dbt var `topics`: topics_setting('weights.news') → 0.5. There are no defaults in code: a run without the var fails (dbt parse, which executes nothing, gets none). topics_as_of() is the run day in Warsaw, or the var topics_as_of (YYYY-MM-DD) for a replay or a trial.
- And it defines: topics_setting, topics_as_of

Evidence: warehouse/macros/topics.sql

## SH-69 Macro file unctad.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then Silver model of one UNCTAD Data Hub table (entity of bronze.unctad_rows): one row per row of the newest Landing copy. Every Data Hub CSV has the same shape: a time field first (Year, Period or Quarter, with an optional "<time> Label"), dimension code/label pairs ("Economy" and "Economy Label", "Flow" and "Flow Label"…) and measures, each a value column with "<measure> Footnote" and "<measure> Missing value" next to it. The macro finds them by name, so a table that adds a measure or a dimension keeps loading: economy and economy_label are columns (null for tables without economies), the other dimensions are JSON maps of code and label by dimension name, the measures JSON maps of value (double), footnote and missing-value reason by measure name.
- And it defines: finds, unctad_table

Evidence: warehouse/macros/unctad.sql

## SH-70 Macro file arimr_payments.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then ARiMR direct payments (#2487): published in PLN, the KPI in million PLN (D33, ÷ 1e6); highest Poland campaign 2022 = 16,858,050,328 PLN = 16,858 mln (report of 30.09.2026, probe 43345651745). Checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/); the build stage has tests/arimr_payments_value_range.sql.
- And it defines: poc_value_range__arimr_payments

Evidence: warehouse/macros/value_range/arimr_payments.sql

## SH-71 Macro file barometr_zawodow.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then Barometr Zawodów (PLS-030, #454): occupations an edition puts in deficit, per area and forecast year; a count between 0 and the number of occupations assessed (168 on the Poland poster for 2026, Dev probe 45896169831).
- And it defines: poc_value_range__barometr_zawodow

Evidence: warehouse/macros/value_range/barometr_zawodow.sql

## SH-72 Macro file bis.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then BIS (#2861): draft KPIs, measured in Dev trial 43290214779. policy_rate: per cent per year, -0.75 to 355,085.64 (BR, hyperinflation, as the BIS publishes it), Poland 2026-10 = 3.75; the upper bound only catches a broken file. house_price_growth and real_house_price_growth: residential property prices, year-on-year change in per cent, nominal -42.25 to 360.35 (IT, 1940s), real -45.84 to 59.64 (LT); Poland 2026-Q2 = 6.29 and 3.29. credit_to_gdp: credit to the private non-financial sector, % of GDP, 7.5 to 482.6 (LU), Poland 2026-Q1 = 57.1. debt_service_ratio: private non-financial sector, per cent of income, 3.0 to 40.2 (BR), Poland 6.3. reer: index, 2020 = 100, 9.59 to 519.14 (AR).
- And it defines: poc_value_range__bis

Evidence: warehouse/macros/value_range/bis.sql

## SH-73 Macro file ceidg.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then ceidg (#3049): active CEIDG entries, Poland 2,641,996 on 30 Nov 2026 (Dev probe 46423647984), mazowieckie 378,432; checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/).
- And it defines: poc_value_range__ceidg

Evidence: warehouse/macros/value_range/ceidg.sql

## SH-74 Macro file cepik.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then CEPiK vehicle registrations (#2966): vehicles registered in a month; Poland is the largest area: 206,017 in March 2026 (CEPiK workbook of 22 Oct 2026, Dev probe 43340837086); a monthly count above 1 million is a scale error.
- And it defines: poc_value_range__cepik

Evidence: warehouse/macros/value_range/cepik.sql

## SH-75 Macro file cez_open_data.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then cez_open_data (#3436, #3437): persons vaccinated against COVID-19 in pharmacies in one powiat and day 5 to 4,000 (values below 5 are suppressed); pharmacist prescriptions in one voivodeship, month and status up to 58,385 (Dev trial 46514274831); COVID-19 cases reported in one area and day up to about 35,000 (Poland, April 2021), deaths up to about 1,000, shares of fully vaccinated residents 0 to 100 % (PLS-038, #3478). The bounds are checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/).
- And it defines: poc_value_range__cez_open_data

Evidence: warehouse/macros/value_range/cez_open_data.sql

## SH-76 Macro file cez_registers.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then Centrum e-Zdrowia registers (#3499, #3500, #3501), Dev probe 46594684256: Poland is the largest area, 13,697 active pharmacies (30 Nov 2026), 23,040 medicinal products and 364 active wholesalers (29 Nov 2026); a count above 50,000, 100,000 or 5,000 is a reading error, not growth. The bounds are checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/).
- And it defines: poc_value_range__cez_registers

Evidence: warehouse/macros/value_range/cez_registers.sql

## SH-77 Macro file cie_sio.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then SIO teachers (#3130): persons, all grades, Poland 30 Sep 2006 = 649,745 (Dev probe 43800731510).
- And it defines: poc_value_range__cie_sio

Evidence: warehouse/macros/value_range/cie_sio.sql

## SH-78 Macro file crossref.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then Crossref works with affiliation text naming Poland or Polska per publication year (#553): largest PL 2022 = 29,413 works (Dev trial 43336945209).
- And it defines: poc_value_range__crossref

Evidence: warehouse/macros/value_range/crossref.sql

## SH-79 Macro file dane_gov_pl.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then dane.gov.pl catalogue (#3263): datasets and distributions per month of last modification, Poland. A month can hold at most the whole catalogue (10,001 datasets, 672,460 distributions in Dev trial 45827739830); largest months 2,942 datasets (2025-09) and 198,552 distributions (2026-01), 0 rows outside these bounds (same trial).
- And it defines: poc_value_range__dane_gov_pl

Evidence: warehouse/macros/value_range/dane_gov_pl.sql

## SH-80 Macro file ecb.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then ECB (#2758): the ECB's HICP is Eurostat's HICP republished (TITLE_COMPL "Statistical Office of the European Commission (Eurostat)"), so it takes Eurostat's bound; EUR/PLN monthly average 4.3813 in 2026-10 and daily 4.0712-4.4038 since 1999 (EXR, Dev trial 43099368908), NBP's bound.
- And it defines: poc_value_range__ecb

Evidence: warehouse/macros/value_range/ecb.sql

## SH-81 Macro file eea.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then EEA GovReg (#2424): published in Gg (kt) CO2e, the KPI in Mt CO2e (D33, ÷ 1000); highest member DE 1,253,128 kt = 1,253.1 Mt (total excl. LULUCF, 1990-2024, Dev trial 43282453427).
- And it defines: poc_value_range__eea

Evidence: warehouse/macros/value_range/eea.sql

## SH-82 Macro file eli_pl.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then ELI Poland (#483): acts published per month in Dziennik Ustaw, Poland, all types; only months with an act have a row, so the lowest value is 1; largest month 435 acts (April 2004; Dev trial 43856642960, every month 1918-2026). A month above 5,000 acts is a counting error.
- And it defines: poc_value_range__eli_pl

Evidence: warehouse/macros/value_range/eli_pl.sql

## SH-83 Macro file epo_statistics.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then EPO patent statistics (#3320): counts per country of residence and year, 2016-2025 (2025 edition, Dev probe 45924424161): published zeros for small countries (e.g. Angola, Aruba), Poland 393 (2016) to 692 (2024) applications and 180 (2016) to 327 (2025) grants; the largest series are the world 'Total' (WB:WLD), 159,087 to 201,974 applications and 81,754 to 137,784 grants. The bounds are checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/).
- And it defines: poc_value_range__epo_statistics

Evidence: warehouse/macros/value_range/epo_statistics.sql

## SH-84 Macro file eurostat.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then Eurostat. population: persons; largest area EEA31 2020 = 519,826,027 (demo_pjan, #2788). gdp_current_prices: million EUR (CP_MEUR), and million national currency (CP_MNAC), largest HU 2025 = 87,307,647 million HUF (nama_10_gdp, #2788). core_inflation: 550.6 (Dev trial 43093114523: a candidate country in the 1990s). min_wage: national currencies; 322,800 (Dev trial 43093114523). industrial_production: % change on a year earlier. construction_output: % change on a year earlier; 261 (Dev trial 43093114523). The bounds from core_inflation on came with the slice needs-block rows (#2743).
- And it defines: poc_value_range__eurostat

Evidence: warehouse/macros/value_range/eurostat.sql

## SH-85 Macro file faostat.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then FAOSTAT (#2402), Dev trial 43159213097. ghg_emissions: published in kt CO2eq, the KPI in Mt CO2e since D33 (÷ 1000); World 54,253,565 kt = 54,253.565 Mt (all sectors without LULUCF, 2024). area: published in 1000 ha, the KPI in km² since D33 (× 10); World land area 13,040,161.55 thousand ha = 130,401,615.5 km².
- And it defines: poc_value_range__faostat

Evidence: warehouse/macros/value_range/faostat.sql

## SH-86 Macro file gddkia_gpr.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then GDDKiA traffic census (#2999): length-weighted SDRR of motor vehicles on national roads, vehicles per day; evidence in the PR's Dev trial.
- And it defines: poc_value_range__gddkia_gpr

Evidence: warehouse/macros/value_range/gddkia_gpr.sql

## SH-87 Macro file gddkia_mop.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then GDDKiA rest areas (#2995), Dev trial 45829412455: Poland is the largest area, 424 rest areas in the September 2026 edition (łódzkie the largest voivodeship, 58); a count above 2,000 is a reading error, not growth. The bound is checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/).
- And it defines: poc_value_range__gddkia_mop

Evidence: warehouse/macros/value_range/gddkia_mop.sql

## SH-88 Macro file gios_groundwater.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then GIOŚ groundwater monitoring (#2870): share of monitoring points with a sample above 50 mg/l nitrate, a per cent of points, 0 to 100 by definition (Dev probe 45810873298: 36 to 67 of 716 to 1,404 nitrate results a year above 50 mg/l in Poland).
- And it defines: poc_value_range__gios_groundwater

Evidence: warehouse/macros/value_range/gios_groundwater.sql

## SH-89 Macro file gios_surface_water.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then GIOŚ surface-water status (#3312): share of the assessed surface water bodies in good overall status, a per cent of water bodies, 0 to 100 by definition (Dev probe 45924431424: 43 of 3,837 bodies, 1.12 %).
- And it defines: poc_value_range__gios_surface_water

Evidence: warehouse/macros/value_range/gios_surface_water.sql

## SH-90 Macro file gis_sanitary.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then gis_sanitary (#442): per cent of food samples disqualified, a share of samples (0 to 100; printed 2,13 to 4,02 for all foodstuffs 2012-2025 in the Dev trial). The bound is checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/).
- And it defines: poc_value_range__gis_sanitary

Evidence: warehouse/macros/value_range/gis_sanitary.sql

## SH-91 Macro file gleif.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py, values in the KPI's unit, min and max of all its measures): lei_issued 1 (GN) to 342,335 (IN), Poland 2026-12-02 = 25,520.
- And it defines: poc_value_range__gleif

Evidence: warehouse/macros/value_range/gleif.sql

## SH-92 Macro file gugik_bdot10k.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then GUGiK BDOT10k (#3097): powiat packages in the index; Poland is the largest area: 380 (index read 26 Nov 2026, Dev 45827286618); there are 380 powiats, so 500 leaves room for a reform without hiding a doubled index.
- And it defines: poc_value_range__gugik_bdot10k

Evidence: warehouse/macros/value_range/gugik_bdot10k.sql

## SH-93 Macro file gugik_prg.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py, values in the KPI's unit, min and max of all its measures): area 3.32 (TERC:2801021) to 35,558.6 (TERC:14).
- And it defines: poc_value_range__gugik_prg

Evidence: warehouse/macros/value_range/gugik_prg.sql

## SH-94 Macro file gugik_prng.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then GUGiK PRNG (#2971): localities in the register, Poland is the largest area: 124,236 (export 2026-11-12, Dev probe 43328622271).
- And it defines: poc_value_range__gugik_prng

Evidence: warehouse/macros/value_range/gugik_prng.sql

## SH-95 Macro file gus_bdl.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then GUS BDL. unemployment_rate: percent of the labour force, BDL P2361 up to 14.3 (#2788). industrial_production: index, previous year = 100. employment_enterprise: persons; Poland 6,702,934 in 2026-08. median_wage: PLN; Poland 7,530.45 in 2026-03. price_m2_secondary: PLN per m2; 2,202 the lowest (Dev trial 43093114523). The bounds from adult_learning on came with the slice needs-block rows (#2743). #3602 (Dev trial 48024845680, production Gold of 8 Dec): live_births (P1873) 83 to 413,300 (Poland 2010), Poland 2025 = 238,264; dwellings_completed (P3824) 5 to 238,490 (Poland 2022), Poland 2025 = 208,297; population_density (P2425, persons per km2) 17.7 to 4,004.8 (TERC:2476, 2010), Poland 2025 = 118.9.
- And it defines: poc_value_range__gus_bdl

Evidence: warehouse/macros/value_range/gus_bdl.sql

## SH-96 Macro file gus_culture.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then GUS publication tables (#2893), counts per year; Poland is the largest area: museum visits 46,242,767 (2025), cinema admissions 61,949,490 (2019), library users 5,983,725 (2019) (Dev trial 43298219762).
- And it defines: poc_value_range__gus_culture

Evidence: warehouse/macros/value_range/gus_culture.sql

## SH-97 Macro file gus_culture_participation.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then GUS publication tables (#2893): survey shares are % of persons 15+ (Dev trial 43298219762).
- And it defines: poc_value_range__gus_culture_participation

Evidence: warehouse/macros/value_range/gus_culture_participation.sql

## SH-98 Macro file gus_dbw.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then GUS DBW. gdp_current_prices: million PLN, Poland only; 2025 = 3.915e6 (1038_16_105_4; Eurostat CP_MNAC PL is the same order). unemployment_rate: percent of the labour force (LFS/BAEL); 1514_1360_95_3 1.3-6.5 (#2788). gdp_volume_growth: an index, previous period or same quarter of the previous year = 100 (rate = value - 100); Poland published 92.6-111.2 (1038_16_389_3) and 98.0-106.9 (1038_16_92_4), #2788. industrial_production and construction_output: index, same month a year earlier = 100. median_wage: PLN. price_m2_secondary: PLN per m2; 2,202 the lowest (Dev trial 43093114523). The bounds from industrial_production on came with the slice needs-block rows (#2743).
- And it defines: poc_value_range__gus_dbw

Evidence: warehouse/macros/value_range/gus_dbw.sql

## SH-99 Macro file gus_exam_results.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then GUS mean eighth-grade exam results (#449): a share of the maximum number of points, so 0 to 100 by definition (Dev trial 45901699841: 9 to 100 over all subjects and areas; totals: Polish 55-69, mathematics 40-63, English 50-74). The bounds are checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/).
- And it defines: poc_value_range__gus_exam_results

Evidence: warehouse/macros/value_range/gus_exam_results.sql

## SH-100 Macro file gus_health.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then GUS Zdrowie i ochrona zdrowia (#2451), stocks on 31 December; Poland is the largest area: doctors 141,452 (2023), nurses 219,881 (2024), beds in general hospitals 188,820 (2012) (Dev trial on the final code, see the PR). The bounds are checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/).
- And it defines: poc_value_range__gus_health

Evidence: warehouse/macros/value_range/gus_health.sql

## SH-101 Macro file gus_nsp2021.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then GUS census tables (#2897): urban share in % (Dev trial 43288120956). Housing indicators (#2921), TABL. 2 of the housing workbook (Dev probe 46423803745): useful floor area per person 20.4 to 30.8 m2 (Poland 23.3 in 2011, 27.5 in 2021), persons per room 0.66 to 0.99 (Poland 0.81 and 0.71); the bounds catch a scale or column error.
- And it defines: poc_value_range__gus_nsp2021

Evidence: warehouse/macros/value_range/gus_nsp2021.sql

## SH-102 Macro file gus_psr2020.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then GUS census tables (#2897): holdings PL 2010 = 1,509,148; ha per holding, highest 22.22 (lubuskie 2020) (Dev trial 43288120956).
- And it defines: poc_value_range__gus_psr2020

Evidence: warehouse/macros/value_range/gus_psr2020.sql

## SH-103 Macro file gus_tourism.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then GUS publication tables (#2893), counts per year; Poland is the largest area: tourists 42,738,329, overnight stays 104,692,301, bed places 887,158 (2025) (Dev trial 43298219762).
- And it defines: poc_value_range__gus_tourism

Evidence: warehouse/macros/value_range/gus_tourism.sql

## SH-104 Macro file ilostat.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then ILOSTAT (#2861), Dev trial 43290214779. unemployment_rate: per cent of the labour force, 15+, EU27 members, annual and quarterly national series; highest 28.153 (GR, quarterly), Poland 2025 = 3.018; the other sources' bound. Employment rate 43.857 to 83.293, activity rate 45.944 to 85.643, NEET 3.079 to 77.747 (BG), youth unemployment 1.627 to 60.726 (GR).
- And it defines: poc_value_range__ilostat

Evidence: warehouse/macros/value_range/ilostat.sql

## SH-105 Macro file imgw_archive.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then IMGW synoptic stations, Poland and voivodeship monthly means (#2959). Air temperature °C: monthly means -15.28 to 23.8 (1966-2026); precipitation mm per month: Poland at most 182.54 (1997-07), a voivodeship at most 345.97 (śląskie 1997-07, the Oder flood; a voivodeship mean can rest on one station) (Dev trial 43831905694).
- And it defines: poc_value_range__imgw_archive

Evidence: warehouse/macros/value_range/imgw_archive.sql

## SH-106 Macro file irena_stat.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then IRENASTAT (GL-035, #1268): Total Renewable, grid connection All, every country, 2000 on (Dev trial 45868633684, the metrics filter applied to build_irena_stat): capacity 0 MW (published zeros, e.g. Grenada 2007) to 2,258,015.77 MW (China 2025; Poland 2025 38,226.54); generation 0 GWh (e.g. Benin 2006) to 3,340,355.45 GWh (China 2024; Poland 2024 52,674.16).
- And it defines: poc_value_range__irena_stat

Evidence: warehouse/macros/value_range/irena_stat.sql

## SH-107 Macro file itu_datahub.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then ITU DataHub (GL-031, #2418): totals of every economy, the KPI filter applied to build_itu_datahub (Dev trial 45874151208): internet users 0 % (North Korea 2000) to 100 % (Saudi Arabia 2021; Poland 2024 88.58); fixed broadband 0 (Haiti 2012) to 75.75 per 100 (Cayman Islands 2019; Poland 2024 25.36); active mobile broadband 0 (Afghanistan 2007) to 204.68 per 100 (United Arab Emirates 2020; Poland 2024 196.42).
- And it defines: poc_value_range__itu_datahub

Evidence: warehouse/macros/value_range/itu_datahub.sql

## SH-108 Macro file kgpsp_interventions.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then KG PSP standard tables (#2970): incidents a year, Poland and voivodeships, 2016-2025. Measured in Dev trial 45756529767 (Gold build stage): fires 2,441 to 153,520 (Poland 2019); local hazards 6,176 to 428,041 (Poland 2021); false alarms 297 (Podlaskie 2016) to 53,398 (Poland 2024).
- And it defines: poc_value_range__kgpsp_interventions

Evidence: warehouse/macros/value_range/kgpsp_interventions.sql

## SH-109 Macro file kowr_markets.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then KOWR FOB export prices (#457): EUR/t as published; 154 to 358 EUR/t over 1,090 quotations of March 2023 to November 2026 (highest HRW US Gulf, 29.03.2023; Dev trial 45920665418); Rouen wheat 191 (08.10.2025) to 273 (29.03.2023). Checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/); the build stage has tests/kowr_markets_value_range.sql.
- And it defines: poc_value_range__kowr_markets

Evidence: warehouse/macros/value_range/kowr_markets.sql

## SH-110 Macro file kprm_work_list.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then Work list of the Council of Ministers (#2972): drafts published per month, Poland, 13 (Dec 2023) to 105 (Dec 2025) in Dev trial 45757552453; about 600 a year. Only months with a published draft have a row, so the lower bound is 1.
- And it defines: poc_value_range__kprm_work_list

Evidence: warehouse/macros/value_range/kprm_work_list.sql

## SH-111 Macro file mf_biala_lista.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py, values in the KPI's unit, min and max of all its measures): vat_whitelist_entries 3,693,394 (PL) to 3,696,401 (PL), Poland 2026-12-05 = 3,696,401.
- And it defines: poc_value_range__mf_biala_lista

Evidence: warehouse/macros/value_range/mf_biala_lista.sql

## SH-112 Macro file mf_public_debt.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py, values in the KPI's unit, min and max of all its measures): gg_debt_gdp 37.0787 (PL) to 64.5279 (PL), Poland 2026-04-01 = 64.5279.
- And it defines: poc_value_range__mf_public_debt

Evidence: warehouse/macros/value_range/mf_public_debt.sql

## SH-113 Macro file mrirw_zsrir.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then MRiRW ZSRIR (#2484), monthly purchase prices as published, Poland: raw milk zł/100 kg 91.28 (2004-04) to 277.93 (2004-2026); pigs zł/kg live weight 4.25 to 9.16 (2022-2026); consumption wheat zł/t 458.37 to 1,717.14 (2006-2026) (Dev trial 45705794335).
- And it defines: poc_value_range__mrirw_zsrir

Evidence: warehouse/macros/value_range/mrirw_zsrir.sql

## SH-114 Macro file mrpips_social_assistance.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then MRPiPS-03 (#2910): persons granted social assistance, PL 2019 = 1,205,506 (Dev trial 43293740538).
- And it defines: poc_value_range__mrpips_social_assistance

Evidence: warehouse/macros/value_range/mrpips_social_assistance.sql

## SH-115 Macro file mrpips_unemployment.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then MRPiPS (#2778): persons, Poland and voivodeships, end of month.
- And it defines: poc_value_range__mrpips_unemployment

Evidence: warehouse/macros/value_range/mrpips_unemployment.sql

## SH-116 Macro file ms_isws.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then ISWS (#2968): common courts, all cases, Poland; largest 2019 = 17,728,993 received, 16,400,377 resolved; average duration in months, 2011-2025 between 4.05 and 7.15 (ISWS workbooks, Dev trial 43804846162).
- And it defines: poc_value_range__ms_isws

Evidence: warehouse/macros/value_range/ms_isws.sql

## SH-117 Macro file nbp.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then NBP exchange rates: fx_rate. gold_price: PLN per gram of gold of 1000 fineness, 116.35 to 624.92 (2026-03-03), latest 4 Dec 2026 (Dev trial 48024845680, #3602).
- And it defines: 4, poc_value_range__nbp

Evidence: warehouse/macros/value_range/nbp.sql

## SH-118 Macro file nbp_banking.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then NBP capital adequacy and senior loan officer survey (#3464, #3465): Poland. Capital ratios in per cent: total capital ratio 15.2 (2014Q1) to 22.0 (2023Q3), CET1 13.9 to 20.4 (layout probe 46553206750); the bounds 5-40 catch a fraction stored as a per cent or a ratio read from an amount column. The survey's net percentages are fractions between -1 and 1 by their definition (share of easing minus share of tightening answers; -0.998 to 0.962 in the probe). bank_total_capital_ratio is registered by knf_banking; the bounds here are checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/).
- And it defines: poc_value_range__nbp_banking

Evidence: warehouse/macros/value_range/nbp_banking.sql

## SH-119 Macro file nbp_bop.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then NBP balance of payments (#2780): million EUR, Poland; current account 2026-Q2 -6,225, net IIP -283,248 (Dev trial 43163012721). Trade in services (PLG-048, #3510): million PLN, Poland to the World, services total; exports 105,092 (2010) to 488,062 (2025), imports 323,806 (2025) (layout probe 46611572012).
- And it defines: poc_value_range__nbp_bop

Evidence: warehouse/macros/value_range/nbp_bop.sql

## SH-120 Macro file nbp_financial.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then NBP financial accounts and investment funds (#3468, #3469): Poland, layout probe 46557689077, Dev trial 46559835685. Households' financial net worth (S.14, BF.90), million PLN, quarter ends: 511,562 in Q4 2003 (the first), 3,301,412 in Q2 2026 (the last); the bounds 1e5-1e7 catch a value in thousands or in billions. Net asset value of all investment funds (Tab.2), million PLN, quarter ends: 105,877 in Q2 2010 (the first), 458,808 in Q3 2026 (the last); bounds 1e4-5e6. The bounds are checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/).
- And it defines: poc_value_range__nbp_financial

Evidence: warehouse/macros/value_range/nbp_financial.sql

## SH-121 Macro file nbp_interest_rates.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then NBP reference rate: percent per year; highest 24.0 in 1998 (silver.nbp_policy_rates, Dev trial 43093114523).
- And it defines: poc_value_range__nbp_interest_rates

Evidence: warehouse/macros/value_range/nbp_interest_rates.sql

## SH-122 Macro file nbp_monetary.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then NBP monetary statistics (#3398, #3399): Poland, PLN million and per cent. Newest month October 2026 (layout probe and Dev trial 46409169036): M3 2,993,115, M1 2,196,747, currency in circulation 507,712, MFI loans to households 887,288 and to non-financial corporations 463,888, deposits of households 1,574,587. M3 annual growth (per cent) since 2005. The bounds are checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/).
- And it defines: poc_value_range__nbp_monetary

Evidence: warehouse/macros/value_range/nbp_monetary.sql

## SH-123 Macro file nbp_payments.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then NBP cash circulation and payment cards (#3472, #3473): Poland. Bounds from layout probe 46562110939: banknotes and coins in circulation 73,146 (January 2007) to 521,525 PLN million (October 2026); payment cards in issue 3.9 million (1998Q4) to 47.1 million; card transactions 28.3 million (1999Q1) to about 2.9 billion a quarter, worth PLN 2.4 billion to about PLN 360 billion a quarter; ATMs 8,054 (2004Q4) to 24,000. The bounds catch a value read in thousands or millions, or a share row read as a count. The bounds are checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/).
- And it defines: poc_value_range__nbp_payments

Evidence: warehouse/macros/value_range/nbp_payments.sql

## SH-124 Macro file nbp_prices.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then NBP core inflation and inflation expectations (#3451, #3452): Poland. Core measures are indices with the same month of the previous year = 100: about 98 to 112 since 2001 (layout probe 46538497566: January 2001 CPI 107.4, net of food and energy 106.9); the bounds 90-130 catch a rate stored as an index or the other way round. The balance statistic B = (E1 + 1/2 E2) - (1/2 E4 + E5) lies between -100 and 100 by its formula (2008Q3: 28.3). core_inflation is also registered by eurostat; the bounds are checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/).
- And it defines: poc_value_range__nbp_prices

Evidence: warehouse/macros/value_range/nbp_prices.sql

## SH-125 Macro file nbp_reserves.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then NBP official reserve assets and the reserves template (#3457, #3458): Poland, layout probe 46549148928. Official reserve assets, EUR million, month ends: 20,399.1 (January 1998) to 266,776.6 (October 2026); the bounds 1e4-1e6 catch a value in units or in billions. Monetary gold, million fine troy ounces: 3.31 (January 2017) to 22.184 (October 2026); the bounds 1-100 catch tonnes or ounces in units. Predetermined drains on loans, securities and deposits (net, negative as printed), EUR million: -12,312 (April 2019) to -3,356 (April 2017); bounds -1e5 to 1e4. The bounds are checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/).
- And it defines: poc_value_range__nbp_reserves

Evidence: warehouse/macros/value_range/nbp_reserves.sql

## SH-126 Macro file nfz_waiting_times.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then NFZ waiting times (#2956), stable case, Poland the largest area: persons awaiting 4,662,469 (October 2026), waiting lists 74,072 (November 2026 snapshot), Dev trial 45705953620.
- And it defines: poc_value_range__nfz_waiting_times

Evidence: warehouse/macros/value_range/nfz_waiting_times.sql

## SH-127 Macro file oecd.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py, values in the KPI's unit, min and max of all its measures): business_confidence_oecd 83.7058 (TR) to 109.838 (TR), Poland 2026-10-01 = 99.5872; cli_oecd 67.0084 (IN) to 112.364 (TR); consumer_confidence_oecd 89.3918 (LT) to 108.674 (TR), Poland 2026-10-01 = 100.307.
- And it defines: poc_value_range__oecd

Evidence: warehouse/macros/value_range/oecd.sql

## SH-128 Macro file openalex.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then OpenAlex works with an author affiliated with an institution in Poland per publication year (#2996): 87,917 in 2024 (Dev probe 45813299261); a year above 300,000 is a selection or counting error.
- And it defines: poc_value_range__openalex

Evidence: warehouse/macros/value_range/openalex.sql

## SH-129 Macro file owid.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then Our World in Data (CD-031, #2982): consumption-based CO2 in tonnes per person (Global Carbon Budget); the V-Dem electoral democracy index, 0 to 1 by definition; Maddison GDP per capita in international-$ at 2011 prices (bounds as checked in the Dev trial of #2982 on every Gold row). CO2 starts above 0: an exact 0 is a missing value for a populated country and poc_build_owid does not build it. gdp_per_capita is shared with other sources.
- And it defines: poc_value_range__owid

Evidence: warehouse/macros/value_range/owid.sql

## SH-130 Macro file pkw.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then PKW election results (PLG-029, #486): turnout in per cent as published, Poland, voivodeships, powiats and gminas; 0 to 100 by definition (measured 19.81 to 90.88 on 8,670 rows, Dev trial of #3084, 26 Nov 2026).
- And it defines: poc_value_range__pkw

Evidence: warehouse/macros/value_range/pkw.sql

## SH-131 Macro file policja_statistics.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then Police statistics portal (#2969): offences; Poland is the largest area, highest 1,466,643 (2003, all offences; Dev trial 43806377026); % detected as published, 15.5 to 83.0 there, bound 0-100. The bounds are checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/).
- And it defines: poc_value_range__policja_statistics

Evidence: warehouse/macros/value_range/policja_statistics.sql

## SH-132 Macro file pse_reports.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then PSE Reports API v2 (#2870): daily means of 15-minute values for Poland from 2024-06-14. Bounds are the physically plausible range, not the observed one: RCE (PLN/MWh) can be negative on days of surplus generation (15-minute minimum -62.06 on 2025-06-15, Dev probe 45790863668); demand, wind and PV are mean powers of the national system in MW, wide margins around their daily means. The Dev trial of #2870 checks every build row against them.
- And it defines: poc_value_range__pse_reports

Evidence: warehouse/macros/value_range/pse_reports.sql

## SH-133 Macro file pzh_epimeld.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then NIZP PZH-PIB EPIMELD (#443), incidence per 100,000 population as published, Poland and voivodeships 2005-2025; highest values in Dev trial 45909237330: chickenpox 907.9 (Lubuskie 2014), pertussis 153.18 (Łódzkie 2024), measles 10.2 (Mazowieckie 2019). The bounds are checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/).
- And it defines: poc_value_range__pzh_epimeld

Evidence: warehouse/macros/value_range/pzh_epimeld.sql

## SH-134 Macro file radon.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then RAD-on / POL-on (#2990), counts on the download day; Poland is the largest area: 840 institutions of every status and 11,696 study programmes of every status in the register (Dev probe 43328619935).
- And it defines: poc_value_range__radon

Evidence: warehouse/macros/value_range/radon.sql

## SH-135 Macro file rpwdl.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then RPWDL register counts (#2958), Poland the largest area: active healthcare providers 29,845 ledgers and practices 234,327 in the 16 November 2026 files (Dev trials 43796970764, 43813074556).
- And it defines: poc_value_range__rpwdl

Evidence: warehouse/macros/value_range/rpwdl.sql

## SH-136 Macro file sejm.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then Sejm (#481): held sitting days per month (a month has at most 31 days), votings and prints per month, Poland; largest months: 9 sitting days (2026-07), 709 votings (2020-02), 175 prints (2025-07) (Dev trial 45755790301).
- And it defines: poc_value_range__sejm

Evidence: warehouse/macros/value_range/sejm.sql

## SH-137 Macro file senat.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then Senate (#482): sitting days per month of finished sittings (a month has at most 31 days) and votes per month, Poland. Not yet measured (no trial got past the site's bot check, #482): probe 43326678967 saw 491 votes on 16 sitting days (about 31 a day), so a month of 8 sitting days gives about 250; 2,000 leaves room for an amendment- heavy month and still catches a count of the wrong unit. A month without a sitting has no row, so the lower bound is 1.
- And it defines: poc_value_range__senat

Evidence: warehouse/macros/value_range/senat.sql

## SH-138 Macro file sw_statistics.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then sw_statistics (#3428): persons held, Poland, 67,894 to 72,853 in the monthly workbooks read by the probes (Dev runs 46468246922, 46468688690; September 2020 to October 2026); occupancy of residential wards 83.8 to 88.3 % there. The bounds are checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/).
- And it defines: poc_value_range__sw_statistics

Evidence: warehouse/macros/value_range/sw_statistics.sql

## SH-139 Macro file ted_notices.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then TED notices of Polish buyers per publication month (#2976): Poland 7,513 to 12,578, largest voivodeship 3,448 (Mazowieckie, Oct 2025) (Dev trial 43344674034); about 115,000 a year in 2025.
- And it defines: poc_value_range__ted_notices

Evidence: warehouse/macros/value_range/ted_notices.sql

## SH-140 Macro file ulc_airports.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then ULC airport traffic (#2967), quarterly counts as published; highest total (all airports) Q3 2025: 21,241,797 passengers, 140,633 operations (Dev trial 43831892099). The bounds are checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/).
- And it defines: poc_value_range__ulc_airports

Evidence: warehouse/macros/value_range/ulc_airports.sql

## SH-141 Macro file un_sdg.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then UN SDG (GL-018, #3316): women_in_parliament is SG_GEN_PARL, the share of seats held by women in the national parliament, per cent of all seats, 27 EU countries 2000-2026: 0.0 to 47.28 (Dev probe 45935909818; Poland 2026 31.52). A share cannot leave 0-100.
- And it defines: poc_value_range__un_sdg

Evidence: warehouse/macros/value_range/un_sdg.sql

## SH-142 Macro file un_wpp.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then UN WPP: thousand persons as published (D33); largest area World, WPP 2024 medium-variant peak about 10.3 million thousand in the 2080s (10,180,160.751 in 2100; Dev trial 43098260601).
- And it defines: poc_value_range__un_wpp

Evidence: warehouse/macros/value_range/un_wpp.sql

## SH-143 Macro file unctad.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py, values in the KPI's unit, min and max of all its measures): exports_goods 3.864 (MT) to 26,275,141 (WB:WLD), Poland 2025-01-01 = 413,895; exports_services 2,466.72 (LV) to 9,678,582 (WB:WLD), Poland 2025-01-01 = 130,450; fdi_inflow -303,860 (LU) to 2,222,712 (WB:WLD), Poland 2025-01-01 = 13,914.9.
- And it defines: poc_value_range__unctad

Evidence: warehouse/macros/value_range/unctad.sql

## SH-144 Macro file undata.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then UN Statistical Yearbook (#2861), EU27 members and World, selected years, Dev trial 43290214779: GDP in millions of US dollars as published (World 2023 = 105,943,460, Poland 809,201), GDP per capita in US dollars (highest 128,936 LU, Poland 20,876), real GDP growth in per cent (-10.9 to 24.6 IE, Poland 2023 = 0.1), the WDI bounds. Draft KPIs: internet_users, % of the population, 15.6 to 99.3 (LU), Poland 2023 = 86.4; health_expenditure_gdp, current health expenditure, % of GDP, 4.9 to 12.9 (DE), Poland 2022 = 6.4. gerd_gdp: 0.4 to 3.7 % of GDP.
- And it defines: poc_value_range__undata

Evidence: warehouse/macros/value_range/undata.sql

## SH-145 Macro file undp_hdr.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then UNDP HDR (#2861), Dev trial 43290214779. hdi: Human Development Index, 0 to 1 by definition: 0.608 to 0.962 (DK), Poland 2023 = 0.906. life_expectancy: 65.11 to 83.72 years.
- And it defines: poc_value_range__undp_hdr

Evidence: warehouse/macros/value_range/undp_hdr.sql

## SH-146 Macro file unece.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then UNECE Statistical Database (#2861, #2885), 56 member countries, EU-27 and euro area; Dev trial 43306220004 . Unemployment rate, annual, per cent: 0.0 (KZ 1991) to 38.8 (MK), Poland 2025 = 3.1. Population: published in thousands of persons, the KPI in persons (D33, x 1000): 29,000 to 451,935,000 (EU-27), Poland 37,389,000. Industrial production, annual growth in per cent: -36.7 to 39.4 (SK), Poland 2025 = 2.6. CPI growth -8.0 to 20,757.4 (AM, 1990s hyperinflation), PPI growth -46.4 to 7,687.6 (UA). Monthly seasonally adjusted unemployment rate 0.5 to 36.7 (MK 2006-08), Poland 2026-02 = 3.2 (Dev trial 48024845680, #3602).
- And it defines: poc_value_range__unece

Evidence: warehouse/macros/value_range/unece.sql

## SH-147 Macro file unesco_uis.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then UNESCO UIS (#2411), Dev trial 43159213097. gerd_gdp: % of GDP; highest 6.35 (all areas). tertiary_attainment: % of population 25+; capped at 100 (all areas max 73.91).
- And it defines: poc_value_range__unesco_uis

Evidence: warehouse/macros/value_range/unesco_uis.sql

## SH-148 Macro file unhcr.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then UNHCR (#2415): persons; highest refugees 4,404,995 (all asylum countries 1951-2025, Dev trial 43282453427). The bound is checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/).
- And it defines: poc_value_range__unhcr

Evidence: warehouse/macros/value_range/unhcr.sql

## SH-149 Macro file uprp_statistics.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then UPRP annual reports (#3265): Poland a year, 2015-2025, read locally from the Dev probe texts (45811725126, 45813573663) and in the PR's Dev trial: invention applications 3,314 (2022) to 4,818 (2015); patents granted 2,043 (2024) to 3,548 (2016); trademark applications 14,471 (2022) to 18,763 (2025); industrial design applications 839 (2025) to 1,214 (2021).
- And it defines: poc_value_range__uprp_statistics

Evidence: warehouse/macros/value_range/uprp_statistics.sql

## SH-150 Macro file ure_prices.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then URE energy price indicators (#2870): prices as published, Poland. Measured on the pages read on 26 Nov 2026 (Dev probe 45790234209): competitive market yearly 155.44 (2008) to 759.29 PLN/MWh (2023), quarterly 160.60 (2017 Q1) to 889.69 PLN/MWh (2023 Q1); households 0.4862 (2019) to 0.9198 PLN/kWh (2025); gas imported from EU/EFTA states 30.89 (2020 Q2) to 886.88 PLN/MWh (2022 Q3). Bounds leave room for a price shock (about 3x).
- And it defines: poc_value_range__ure_prices

Evidence: warehouse/macros/value_range/ure_prices.sql

## SH-151 Macro file uzp_bzp.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then e-Zamówienia BZP (#2981), Dev trial 45767597789 (complete months 2026-01 to 2026-10). bzp_notices: Poland is the largest area, 26,213 notices in July 2026; a month above 100,000 is a scale or date-filter error. bzp_contract_value (mln PLN in the KPI layer): Poland's highest month is April 2026, 98,414 mln PLN, of which one result notice reports 90,051 mln PLN (a value as published, not checked); a month above 200,000 mln PLN is a scale error. The bounds are checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/).
- And it defines: poc_value_range__uzp_bzp

Evidence: warehouse/macros/value_range/uzp_bzp.sql

## SH-152 Macro file who.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then WHO data.who.int (#2408): years; highest 87.37 (all areas, 2000-2021, Dev trial 43159213097).
- And it defines: poc_value_range__who

Evidence: warehouse/macros/value_range/who.sql

## SH-153 Macro file wipo_ip_stats.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then WIPO IP Statistics (GL-032, #1262): patent grants, total of the technology fields, countries only, 2000-2022 (file of April 2024; Dev trial 45875926273, the KPI filter applied to build_wipo_ip_stats): by filing office 1 (Ireland 2005) to 798,431 (China 2022; Poland 2022 2,222), by applicant origin 1 (Montenegro 2008) to 736,101 (China 2022; Poland 2022 2,750); counts are at least 1 (the files have no zero rows).
- And it defines: poc_value_range__wipo_ip_stats

Evidence: warehouse/macros/value_range/wipo_ip_stats.sql

## SH-154 Macro file world_bank_es.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then World Bank Enterprise Surveys (GL-010, #3315): all-firms totals of every economy, the KPI filter applied to build_world_bank_es (Dev trial 45932158707): bribery incidence 0 % (Sweden 2024) to 70.49 % (Liberia 2009; Poland 2025 8.02); access to finance a major constraint 0 % (Kuwait 2025) to 74.97 % (Burkina Faso 2009; Poland 2025 24.82); days to obtain an operating licence 1.21 (Poland 2019) to 193.11 (Korea 2024; Poland 2025 2.94), bound one year.
- And it defines: poc_value_range__world_bank_es

Evidence: warehouse/macros/value_range/world_bank_es.sql

## SH-155 Macro file world_bank_findex.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then Findex (#2931): published as a share 0-1, the KPI in per cent of adults (D33, × 100); all areas 2011-2024: 0.40 to 100.0 (Dev trial 43310863075). A share converted twice passes 100.
- And it defines: poc_value_range__world_bank_findex

Evidence: warehouse/macros/value_range/world_bank_findex.sql

## SH-156 Macro file world_bank_gem.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then World Bank GEM (#2373), Dev trial 43283254888. cpi_annual_rate: CPI % y-o-y, EU27 members 1987-2026: -6.5 to 3,453.3 (1990s hyperinflation). unemployment_rate_monthly_sa: %, 0.1 to 28.7 (GR 2013-07), Poland 2026-07 = 5.9 (Dev trial 48024845680, #3602).
- And it defines: poc_value_range__world_bank_gem

Evidence: warehouse/macros/value_range/world_bank_gem.sql

## SH-157 Macro file world_bank_icp.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py, values in the KPI's unit, min and max of all its measures): gdp_per_capita_pps 816.307 (BI) to 137,948 (LU), Poland 2021-01-01 = 40,022.8; price_level_index 26.3572 (AF) to 197.814 (BM), Poland 2021-01-01 = 70.7217.
- And it defines: poc_value_range__world_bank_icp

Evidence: warehouse/macros/value_range/world_bank_icp.sql

## SH-158 Macro file world_bank_ids.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then World Bank IDS (#2931): published in current US$, the KPI in million US$ (D33, ÷ 1,000,000); highest is the low- and middle-income group in 2025: stocks 9,445,018, debt service 1,398,784 (Dev trial 43310863075). A value left in US$ passes the bound for every economy with more than 30 (10) million US$.
- And it defines: poc_value_range__world_bank_ids

Evidence: warehouse/macros/value_range/world_bank_ids.sql

## SH-159 Macro file world_bank_wdi.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then World Bank WDI. population: persons; largest area WLD 2025 = 8,215,424,893 (API SP.POP.TOTL, #2788). gdp_current_prices: million US$ since D33 (the KPI converts the published US$ by scale), the former bound 3e14 US$ / 1e6; and current local currency units, largest IR 2025 = 2.693e17 IRR as published (NY.GDP.MKTP.CN, #2788). #3602 (Dev trial 48024845680, production Gold of 8 Dec): employment_rate_15plus (SL.EMP.TOTL.SP.ZS, per cent) 19.841 to 87.461 (QA 2022), Poland 2025 = 56.577; net_migration (SM.POP.NETM, persons) -10,308,971 to 10,261,166 (WB:HIC 2022), Poland 2025 = -330,820.
- And it defines: poc_value_range__world_bank_wdi

Evidence: warehouse/macros/value_range/world_bank_wdi.sql

## SH-160 Macro file world_bank_wgi.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py, values in the KPI's unit, min and max of all its measures): wgi_control_of_corruption -2.09597 (SS) to 2.4853 (SE), Poland 2025-01-01 = 0.848441; wgi_government_effectiveness -2.48593 (KP) to 2.31022 (SG), Poland 2025-01-01 = 0.796274; wgi_political_stability -3.0482 (SO) to 1.76267 (GL), Poland 2025-01-01 = 0.693775; wgi_regulatory_quality -2.95652 (SO) to 2.26784 (LU), Poland 2025-01-01 = 0.788715; wgi_rule_of_law -2.52411 (SO) to 2.09736 (FI), Poland 2025-01-01 = 0.568917; wgi_voice_accountability -2.43947 (AF) to 1.87019 (NO), Poland 2025-01-01 = 0.818719.
- And it defines: poc_value_range__world_bank_wgi

Evidence: warehouse/macros/value_range/world_bank_wgi.sql

## SH-161 Macro file wto_stats.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then WTO Stats, OECD-WTO BaTIS BPM6 (#3317): Poland's total services exports and imports with the World, final value, US$ million as published; Dev trial 45935187389: exports 18,148.8 (2005) to 130,450.3 (2025), imports 14,946.0 (2005) to 86,091.2 (2025). Checked by tests/kpi_value_range.sql for every defined KPI (semantic_models/kpi/).
- And it defines: poc_value_range__wto_stats

Evidence: warehouse/macros/value_range/wto_stats.sql

## SH-162 Macro file zus_psz.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py, values in the KPI's unit, min and max of all its measures): zus_pension_avg 2,253.24 (PL) to 4,204.4 (PL), Poland 2025-01-01 = 4,204.4.
- And it defines: poc_value_range__zus_psz

Evidence: warehouse/macros/value_range/zus_psz.sql

## SH-163 Macro file xlsx_cells.sql `observed`
- Given a model or test that calls it
- When dbt compiles
- Then Workbook sources (bronze.<source>_cells, ingestion/common/xlsx_cells.py): helpers for Silver. xlsx_newest_cells(relation): the cells of the newest Landing copy of each entity (one row per cell; a cell loaded twice from the same file is kept once). xlsx_wide_series(relation, sheets=none): the time-series sheets (all sheets when none) of a workbook in long form. A sheet holds one or more blocks; a block starts at a header row (a row with at least three date cells from column 2 on) and its title is the nearest text in column 1 above the header. Every row under the header (until the next header) whose column 1 is text is an item; its numeric cells under a header date are the values.
- And it defines: xlsx_newest_cells, xlsx_wide_series

Evidence: warehouse/macros/xlsx_cells.sql

## Coverage: code paths and requirements

| Path | Requirements |
|---|---|
| `warehouse/macros/drop_relation.sql` | SH-53 |
| `warehouse/macros/generate_alias_name.sql` | SH-54 |
| `warehouse/macros/generate_schema_name.sql` | SH-55 |
| `warehouse/macros/gus_grid.sql` | SH-56 |
| `warehouse/macros/gus_matrix.sql` | SH-57 |
| `warehouse/macros/gus_tables.sql` | SH-58 |
| `warehouse/macros/m49.sql` | SH-07 |
| `warehouse/macros/materializations/gold_external.sql` | SH-59 |
| `warehouse/macros/materializations/table.sql` | SH-60 |
| `warehouse/macros/poc_blocks.sql` | SH-61 |
| `warehouse/macros/poc_breakdown.sql` | SH-62 |
| `warehouse/macros/poc_incremental.sql` | SH-63 |
| `warehouse/macros/poc_keys.sql` | SH-64 |
| `warehouse/macros/poc_metrics.sql` | SH-65 |
| `warehouse/macros/reset_csv_table.sql` | SH-66 |
| `warehouse/macros/snapshot_history.sql` | SH-08 |
| `warehouse/macros/source_registration.sql` | SH-67 |
| `warehouse/macros/topics.sql` | SH-68 |
| `warehouse/macros/unctad.sql` | SH-69 |
| `warehouse/macros/value_range/arimr_payments.sql` | SH-70 |
| `warehouse/macros/value_range/barometr_zawodow.sql` | SH-71 |
| `warehouse/macros/value_range/bis.sql` | SH-72 |
| `warehouse/macros/value_range/ceidg.sql` | SH-73 |
| `warehouse/macros/value_range/cepik.sql` | SH-74 |
| `warehouse/macros/value_range/cez_open_data.sql` | SH-75 |
| `warehouse/macros/value_range/cez_registers.sql` | SH-76 |
| `warehouse/macros/value_range/cie_sio.sql` | SH-77 |
| `warehouse/macros/value_range/crossref.sql` | SH-78 |
| `warehouse/macros/value_range/dane_gov_pl.sql` | SH-79 |
| `warehouse/macros/value_range/ecb.sql` | SH-80 |
| `warehouse/macros/value_range/eea.sql` | SH-81 |
| `warehouse/macros/value_range/eli_pl.sql` | SH-82 |
| `warehouse/macros/value_range/epo_statistics.sql` | SH-83 |
| `warehouse/macros/value_range/eurostat.sql` | SH-84 |
| `warehouse/macros/value_range/faostat.sql` | SH-85 |
| `warehouse/macros/value_range/gddkia_gpr.sql` | SH-86 |
| `warehouse/macros/value_range/gddkia_mop.sql` | SH-87 |
| `warehouse/macros/value_range/gios_groundwater.sql` | SH-88 |
| `warehouse/macros/value_range/gios_surface_water.sql` | SH-89 |
| `warehouse/macros/value_range/gis_sanitary.sql` | SH-90 |
| `warehouse/macros/value_range/gleif.sql` | SH-91 |
| `warehouse/macros/value_range/gugik_bdot10k.sql` | SH-92 |
| `warehouse/macros/value_range/gugik_prg.sql` | SH-93 |
| `warehouse/macros/value_range/gugik_prng.sql` | SH-94 |
| `warehouse/macros/value_range/gus_bdl.sql` | SH-95 |
| `warehouse/macros/value_range/gus_culture.sql` | SH-96 |
| `warehouse/macros/value_range/gus_culture_participation.sql` | SH-97 |
| `warehouse/macros/value_range/gus_dbw.sql` | SH-98 |
| `warehouse/macros/value_range/gus_exam_results.sql` | SH-99 |
| `warehouse/macros/value_range/gus_health.sql` | SH-100 |
| `warehouse/macros/value_range/gus_nsp2021.sql` | SH-101 |
| `warehouse/macros/value_range/gus_psr2020.sql` | SH-102 |
| `warehouse/macros/value_range/gus_tourism.sql` | SH-103 |
| `warehouse/macros/value_range/ilostat.sql` | SH-104 |
| `warehouse/macros/value_range/imgw_archive.sql` | SH-105 |
| `warehouse/macros/value_range/irena_stat.sql` | SH-106 |
| `warehouse/macros/value_range/itu_datahub.sql` | SH-107 |
| `warehouse/macros/value_range/kgpsp_interventions.sql` | SH-108 |
| `warehouse/macros/value_range/kowr_markets.sql` | SH-109 |
| `warehouse/macros/value_range/kprm_work_list.sql` | SH-110 |
| `warehouse/macros/value_range/mf_biala_lista.sql` | SH-111 |
| `warehouse/macros/value_range/mf_public_debt.sql` | SH-112 |
| `warehouse/macros/value_range/mrirw_zsrir.sql` | SH-113 |
| `warehouse/macros/value_range/mrpips_social_assistance.sql` | SH-114 |
| `warehouse/macros/value_range/mrpips_unemployment.sql` | SH-115 |
| `warehouse/macros/value_range/ms_isws.sql` | SH-116 |
| `warehouse/macros/value_range/nbp.sql` | SH-117 |
| `warehouse/macros/value_range/nbp_banking.sql` | SH-118 |
| `warehouse/macros/value_range/nbp_bop.sql` | SH-119 |
| `warehouse/macros/value_range/nbp_financial.sql` | SH-120 |
| `warehouse/macros/value_range/nbp_interest_rates.sql` | SH-121 |
| `warehouse/macros/value_range/nbp_monetary.sql` | SH-122 |
| `warehouse/macros/value_range/nbp_payments.sql` | SH-123 |
| `warehouse/macros/value_range/nbp_prices.sql` | SH-124 |
| `warehouse/macros/value_range/nbp_reserves.sql` | SH-125 |
| `warehouse/macros/value_range/nfz_waiting_times.sql` | SH-126 |
| `warehouse/macros/value_range/oecd.sql` | SH-127 |
| `warehouse/macros/value_range/openalex.sql` | SH-128 |
| `warehouse/macros/value_range/owid.sql` | SH-129 |
| `warehouse/macros/value_range/pkw.sql` | SH-130 |
| `warehouse/macros/value_range/policja_statistics.sql` | SH-131 |
| `warehouse/macros/value_range/pse_reports.sql` | SH-132 |
| `warehouse/macros/value_range/pzh_epimeld.sql` | SH-133 |
| `warehouse/macros/value_range/radon.sql` | SH-134 |
| `warehouse/macros/value_range/rpwdl.sql` | SH-135 |
| `warehouse/macros/value_range/sejm.sql` | SH-136 |
| `warehouse/macros/value_range/senat.sql` | SH-137 |
| `warehouse/macros/value_range/sw_statistics.sql` | SH-138 |
| `warehouse/macros/value_range/ted_notices.sql` | SH-139 |
| `warehouse/macros/value_range/ulc_airports.sql` | SH-140 |
| `warehouse/macros/value_range/un_sdg.sql` | SH-141 |
| `warehouse/macros/value_range/un_wpp.sql` | SH-142 |
| `warehouse/macros/value_range/unctad.sql` | SH-143 |
| `warehouse/macros/value_range/undata.sql` | SH-144 |
| `warehouse/macros/value_range/undp_hdr.sql` | SH-145 |
| `warehouse/macros/value_range/unece.sql` | SH-146 |
| `warehouse/macros/value_range/unesco_uis.sql` | SH-147 |
| `warehouse/macros/value_range/unhcr.sql` | SH-148 |
| `warehouse/macros/value_range/uprp_statistics.sql` | SH-149 |
| `warehouse/macros/value_range/ure_prices.sql` | SH-150 |
| `warehouse/macros/value_range/uzp_bzp.sql` | SH-151 |
| `warehouse/macros/value_range/who.sql` | SH-152 |
| `warehouse/macros/value_range/wipo_ip_stats.sql` | SH-153 |
| `warehouse/macros/value_range/world_bank_es.sql` | SH-154 |
| `warehouse/macros/value_range/world_bank_findex.sql` | SH-155 |
| `warehouse/macros/value_range/world_bank_gem.sql` | SH-156 |
| `warehouse/macros/value_range/world_bank_icp.sql` | SH-157 |
| `warehouse/macros/value_range/world_bank_ids.sql` | SH-158 |
| `warehouse/macros/value_range/world_bank_wdi.sql` | SH-159 |
| `warehouse/macros/value_range/world_bank_wgi.sql` | SH-160 |
| `warehouse/macros/value_range/wto_stats.sql` | SH-161 |
| `warehouse/macros/value_range/zus_psz.sql` | SH-162 |
| `warehouse/macros/xlsx_cells.sql` | SH-163 |
| `warehouse/seeds/age.csv` | SH-09 |
| `warehouse/seeds/dbw_area.csv` | SH-10 |
| `warehouse/seeds/dimension.csv` | SH-11 |
| `warehouse/seeds/dimension_alias.csv` | SH-12 |
| `warehouse/seeds/domain.csv` | SH-13 |
| `warehouse/seeds/fact_part.csv` | SH-14 |
| `warehouse/seeds/frequency.csv` | SH-15 |
| `warehouse/seeds/geography_v2.csv` | SH-16 |
| `warehouse/seeds/kpi_member.csv` | SH-17 |
| `warehouse/seeds/news_outlet.csv` | SH-18 |
| `warehouse/seeds/nuts_pl.csv` | SH-19 |
| `warehouse/seeds/release_calendar.csv` | SH-20 |
| `warehouse/seeds/release_kpi.csv` | SH-21 |
| `warehouse/seeds/sex.csv` | SH-22 |
| `warehouse/seeds/subject_area.csv` | SH-23 |
| `warehouse/seeds/topic.csv` | SH-24 |
| `warehouse/seeds/topic_keyword.csv` | SH-25 |
| `warehouse/seeds/topic_kpi.csv` | SH-26 |
| `warehouse/seeds/topic_signal.csv` | SH-27 |
| `warehouse/seed_rows/indicator_additivity` | SH-28 |
| `warehouse/seed_rows/indicator_subject` | SH-29 |
| `warehouse/seed_rows/kpi` | SH-30 |
| `warehouse/seed_rows/kpi_measure` | SH-31 |
| `warehouse/seed_rows/kpi_v2_map` | SH-32 |
| `warehouse/seed_rows/licence` | SH-33 |
| `warehouse/seed_rows/map_age` | SH-34 |
| `warehouse/seed_rows/map_sex` | SH-35 |
| `warehouse/seed_rows/measure_name` | SH-36 |
| `warehouse/seed_rows/source` | SH-37 |
| `warehouse/seed_rows/unit` | SH-38 |
| `warehouse/seed_rows/unit_decimals` | SH-39 |
| `warehouse/seed_rows/unit_map` | SH-40 |
| `warehouse/seeds/_seeds.yml` | SH-09, SH-10, SH-11, SH-12, SH-13, SH-14, SH-15, SH-16 … |
| `warehouse/seed_rows.py` | SH-04 |
| `warehouse/changed.py` | SH-05 |
| `warehouse/tests/age_bounds_unique.sql` | SH-41 |
| `warehouse/tests/age_key_bounds.sql` | SH-42 |
| `warehouse/tests/breakdown_text_repeated_dimension.sql` | SH-43 |
| `warehouse/tests/dim_series_measure_frequencies.sql` | SH-44 |
| `warehouse/tests/domain_subject_area.sql` | SH-45 |
| `warehouse/tests/eurostat_nuts_pl_current.sql` | SH-46 |
| `warehouse/tests/eurostat_nuts_pl_former.sql` | SH-47 |
| `warehouse/tests/fact_grain.sql` | SH-48 |
| `warehouse/tests/fact_grain_semiannual.sql` | SH-49 |
| `warehouse/tests/nfz_contracts_agreements_complete.sql` | SH-50 |
| `warehouse/tests/nfz_contracts_agreements_complete_newest.sql` | SH-51 |
| `warehouse/tests/topic_seeds.sql` | SH-52 |

Not covered by any requirement (0): none
