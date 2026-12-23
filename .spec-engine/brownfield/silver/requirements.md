# Silver: behaviour specification

Scope: `warehouse/models/silver/`, `warehouse/entity/` (not `gold_*.sql`), `warehouse/entity.py`, their tests, and the build engine that runs them.

## SI-01 Newest version per entity `inferred`
- Given several landed versions of an entity
- When Silver is built
- Then it holds the newest one, unless the source accumulates

Evidence: `docs/playbook.md` step 5, `bronze_latest_only`. Enforced by: Bronze (one version per entity). The SQL of
every model was not read.

## SI-02 Typed values, source codes kept `observed` (rule) + `inferred` (coverage)
- Given Bronze text values
- When Silver is built
- Then numbers and dates are typed, codes are resolved to labels and kept as published
- And mapping to shared dimensions waits for Gold

Evidence: `docs/playbook.md` step 5, `warehouse/entity/bdl_observations.sql`. Enforced by: nothing.

## SI-03 One row per grain `observed`
- Given a Silver table
- When it is built
- Then no two rows share its grain, and a duplicate fails the build or rejects the entity

Evidence: `docs/playbook.md` step 5, `warehouse/entity.py`. Enforced by: dbt tests, `unique_key` in loaders.
On 22 Dec 2026 the 9 tables that had no check held no repeated rows (opendata and the small tables in full, DBW and Eurostat
on a sample of files). The Eurostat loader checks datasets of up to 30 million rows; a larger one does not fit in memory.

## SI-04 Keys are never empty `observed`
- Given a key column
- When the table is built
- Then an empty value fails the build or rejects the entity

Evidence: `_<source>.yml` tests, `not_null` in loaders. Enforced by: tests. Which columns are keys was not checked.

## SI-05 Traceable to the raw file `observed`
- Given a Silver row
- When its origin is asked
- Then `raw_sha256` leads to the Landing file

Evidence: `docs/playbook.md` step 5 (`not_null` on `raw_sha256`). 35 tables do not carry it (`gaps.md` S4).
Owner, 22 Dec 2026 (`confirmed`): every Silver table carries it; added when a table is changed.

## SI-06 Documented grain `observed`
- Given a Silver table
- When someone reads its description
- Then it says what one row is

Evidence: `docs/playbook.md` step 5. 29 tables have no wording for it (`gaps.md` S5). Enforced by: nothing.

## SI-07 Bounded rebuild `observed`
- Given a model
- When it rebuilds
- Then it is within its row ceiling, or incremental or per entity

Evidence: `full_rebuild:`, `warehouse/entity.py`. Enforced by: `repo_check` and the build.

## SI-08 Declared Silver list `observed`
- Given a source's ingestion/sources/<source>.yaml with a `silver:` list
- When the platform plans or inventories work
- Then every Silver table belongs to exactly one declaring source; declared Gold/Silver lists are the union of warehouse.yaml and the source files

Evidence: warehouse/declared.py

## SI-09 Entity model run per Bronze file `observed`
- Given a source whose loader applies warehouse/entity/<table>.sql
- When a Bronze file has been loaded
- Then the SQL is applied to that one file (`bronze` is the file) and the result replaces that entity's partition in Silver
- And dbt treats the table as a source (silver_entities), not a model

Evidence: warehouse/entity.py, warehouse/models/bronze/sources.yml, design #875

## SI-10 Entity checks before replace `observed`
- Given an entity model result
- When the loader passes not_null, same_rows, unique_key and reject_if checks
- Then a failing check rejects the entity (EntityModelError) and the earlier partition stays
- And a technical failure (EntityRunError) is retried, not rejected
- And unique_key is skipped only above the caller's row limit

Evidence: warehouse/entity.py

## SI-11 Changed-only Silver build `observed`
- Given a scheduled build with an empty filter
- When the build plans
- Then only models that are missing, have changed code, have a rebuilt parent or a newer input are rebuilt
- And a model whose tests failed records no build properties and is rebuilt next time

Evidence: warehouse/changed.py, warehouse/README.md

## SI-12 Stalled model stops the build `observed`
- Given a model that has a table but cannot be planned because an input is missing
- When the changed-only build runs
- Then nothing is built or published and the run fails

Evidence: warehouse/build.py

## SI-13 Catalog errors are retried within limits `observed`
- Given models that failed only on HTTP 429 or an Iceberg commit failure
- When the build ends
- Then it resumes with `dbt retry` after the declared waits, with fewer threads after a commit failure
- And no retry re-runs more than retry_max_nodes nodes, and none would end after the deadline

Evidence: warehouse/build.py, warehouse/warehouse.yaml

## SI-14 Row ceilings after a prod build `observed`
- Given a full-rebuild model that was written
- When its row count is above the declared ceiling
- Then above the ceiling the run warns; above twice the ceiling the run fails

Evidence: warehouse/build.py, warehouse/declared.py

## SI-15 One waiting build covers another `observed`
- Given a changed-only build of another run waiting and not started
- When a new run reaches silver_gold.queue
- Then its build and publish are skipped and the run ends green naming the covering run
- And filtered builds neither cover nor are covered
- And after an API error or 180 minutes of waiting the run enters with a warning

Evidence: warehouse/build_queue.py

## SI-16 Full builds are budgeted `observed`
- Given a plan of many models
- When dbt is about to run
- Then it takes the day's full-build slot; without a slot the run exits 3 and builds nothing
- And catalog requests of dbt are counted through the DuckDB HTTP log

Evidence: warehouse/build.py, warehouse/dbt_http_log.py (#3695)

## SI-17 Only dbt writes Silver and Gold outside loaders `observed`
- Given the dbt project and its profile
- When a model is built on a target other than prod
- Then every table goes to the target's scratch schema under its own model name, so a trial never touches real namespaces
- And Iceberg tables are dropped without CASCADE; seeds are dropped and recreated

Evidence: warehouse/profiles.yml, warehouse/dbt_project.yml, warehouse/macros/

## SI-18 Per-unit incremental Silver `observed`
- Given an incremental Silver model with per-unit strategy (ILOSTAT, BDL)
- When it is rebuilt
- Then only the changed units are replaced; rows whose recipe is no longer current are deleted

Evidence: warehouse/macros/poc_incremental.sql, warehouse/README.md (D44)

## SI-19 Shared table readers `observed`
- Given workbook, UNCTAD and GUS publication Bronze tables
- When Silver reads them
- Then values are found by title, headers and labels, never by fixed cell position
- And a table whose title or header no longer matches yields no rows, which the completeness test reports

Evidence: warehouse/macros/gus_tables.sql, gus_grid.sql, gus_matrix.sql, xlsx_cells.sql, unctad.sql

## SI-20 SDDS calendar year comes from the workbook `inferred`
- Given the SDDS page links a calendar workbook whose file name may not carry the calendar year
- When landing.inspect or landing.extract runs
- Then the entity calendar_<year> takes its year from the title in cell B1, never from the update date in the file name
- And two workbooks for one year, or no calendar workbook, fail the run

Evidence: ingestion/to_landing/sdds_calendar/__init__.py, ingestion/to_bronze/sdds_calendar/__init__.py, Pipeline run 51185432815

Per-table requirements below are generated from the model or source descriptions, declared checks and test headers. A description is what the code says about itself; it was not checked against data.

## SI-21 silver.arimr_payments_direct_payments `observed`
- Given the newest accepted Bronze data of arimr_payments
- When Silver is built
- Then `silver.arimr_payments_direct_payments` holds: ARiMR monthly report "Płatności bezpośrednie" (register PLS-034), tables read from the PDF text layer: applications for area payments, decisions granting them and the amount of direct payments paid (PLN), by campaign and voivodeship ("Razem" = 'polska'), cumulative as of the report date; the newest report holding a campaign wins. Grain: measure_code x area_name x campaign_year. Values as printed; header footnote marks in column_note.
- And these declared checks hold: unique, not_null(measure_code), accepted_values(measure_code), not_null(unit_code), accepted_values(unit_code), not_null(area_name), accepted_values(area_name), not_null(campaign_year), not_null(as_of_date), not_null(column_note), accepted_values(column_note), not_null(value), not_null(raw_sha256)
- And test `arimr_payments_complete` passes: ARiMR direct-payment statistics (silver.arimr_payments_direct_payments): every campaign from 2004 (the first year of direct payments in Poland, printed in the reports) to the newest one of each measure has all 17 areas (Poland = "Razem" and the 16 voivodeships).

Evidence: warehouse/models/silver/arimr_payments/arimr_payments_direct_payments.sql, warehouse/models/silver/arimr_payments/_arimr_payments.yml, ingestion/sources/arimr_payments.yaml

## SI-22 silver.barometr_zawodow_forecasts `observed`
- Given the newest accepted Bronze data of barometr_zawodow
- When Silver is built
- Then `silver.barometr_zawodow_forecasts` holds: Barometr Zawodów (register PLS-030): the forecast category (as printed: deficit, balance, surplus) of every occupation the experts assessed, per forecast year and area, from the edition's posters: Poland from the national poster, the 16 voivodeships from their own posters. Grain: forecast_year x area_code x occupation_name. A forecast, not an observation; occupations by their printed name in each edition (no code, no cross-year mapping). History and trial run: see ingestion/sources/barometr_zawodow.yaml.
- And these declared checks hold: unique, not_null(forecast_year), not_null(area_code), accepted_values(area_code), not_null(occupation_name), not_null(category_key), accepted_values(category_key), not_null(file_kind), accepted_values(file_kind), not_null(raw_sha256)
- And test `barometr_zawodow_forecasts_complete` passes: Barometr Zawodów (register PLS-030): every edition has Poland and the 16 voivodeships, every printed voivodeship name maps to a code, every category label is known, and every poster lists at least 100 occupations (the posters read hold 122-173; fewer means a block was not read).

Evidence: warehouse/models/silver/barometr_zawodow/barometr_zawodow_forecasts.sql, warehouse/models/silver/barometr_zawodow/_barometr_zawodow.yml, ingestion/sources/barometr_zawodow.yaml

## SI-23 silver.bdl_observations `observed`
- Given the newest accepted Bronze data of gus_bdl
- When Silver is built
- Then `silver.bdl_observations` holds: GUS BDL observations, typed, one row per unit (code + name: the export gives the Górnośląsko-Zagłębiowska Metropolia the code of ŚLĄSKIE) × dimensions × year of each subgroup's newest complete download (overlapping parts: identical rows collapse, an empty value gives way to a published one; conflicting values reject the subgroup); variable_id from bdl_variables.

Evidence: warehouse/entity/bdl_observations.sql, warehouse/models/bronze/sources.yml, ingestion/sources/gus_bdl.yaml

## SI-24 silver.bdl_units `observed`
- Given the newest accepted Bronze data of gus_bdl
- When Silver is built
- Then `silver.bdl_units` holds: BDL territorial units from the API metadata: 12-character unit id (KTS-based), name, parent id, level 0–6 (0 Poland … 6 gmina part), kind. One row per unit (unit_id).
- And these declared checks hold: not_null(unit_id), unique(unit_id)

Evidence: warehouse/models/silver/gus_bdl/bdl_units.sql, warehouse/models/silver/gus_bdl/_gus_bdl.yml, ingestion/sources/gus_bdl.yaml

## SI-25 silver.bdl_variables `observed`
- Given the newest accepted Bronze data of gus_bdl
- When Silver is built
- Then `silver.bdl_variables` holds: BDL variables from the API metadata, newest version per subgroup: variable id, labels n1–n5, dimension_key (the labels as a JSON array, as in the website exports), level, measure unit. One row per variable (variable_id).
- And these declared checks hold: not_null(variable_id), unique(variable_id)

Evidence: warehouse/models/silver/gus_bdl/bdl_variables.sql, warehouse/models/silver/gus_bdl/_gus_bdl.yml, ingestion/sources/gus_bdl.yaml

## SI-26 silver.bdot10k_powiat_packages `observed`
- Given the newest accepted Bronze data of gugik_bdot10k
- When Silver is built
- Then `silver.bdot10k_powiat_packages` holds: GUGiK BDOT10k, topographic objects database (register PL-ENV-003; "Baza BDOT10k jest dostępna bezpłatnie i możliwa do dowolnego wykorzystania", geoportal.gov.pl), newest copy of the index of the download packages (WFS PobieranieBDOT10k, feature type BDOT10k_powiaty): one row per powiat package. Grain: package_id (the powiat TERYT code). Powiat name, voivodeship code, update date and year, GML package URL, application schema year and the date the index copy was read (snapshot_date). The packages themselves are not loaded.
- And these declared checks hold: not_null(package_id), unique(package_id), not_null(voivodeship_code), accepted_values(voivodeship_code), not_null(powiat_name), not_null(update_date), not_null(update_year), not_null(url_gml), unique(url_gml), not_null(application_schema), accepted_values(application_schema), not_null(snapshot_date), not_null(raw_sha256)
- And test `gugik_bdot10k_powiat_packages_complete` passes: GUGiK BDOT10k (silver.bdot10k_powiat_packages): the package index is complete. The index of 26 Nov 2026 held all 380 powiats (314 land powiats and 66 cities with powiat rights) in all 16 voivodeships; fewer than 375 packages or fewer than 16 voivodeships (a truncated or wrong answer that still …

Evidence: warehouse/models/silver/gugik_bdot10k/bdot10k_powiat_packages.sql, warehouse/models/silver/gugik_bdot10k/_gugik_bdot10k.yml, ingestion/sources/gugik_bdot10k.yaml

## SI-27 silver.biala_lista_masks `observed`
- Given the newest accepted Bronze data of mf_biala_lista
- When Silver is built
- Then `silver.biala_lista_masks` holds: MF VAT white list virtual-account masks of the newest flat file.

Evidence: warehouse/entity/biala_lista_masks.sql, warehouse/models/bronze/sources.yml, ingestion/sources/mf_biala_lista.yaml

## SI-28 silver.biala_lista_taxpayer_hashes `observed`
- Given the newest accepted Bronze data of mf_biala_lista
- When Silver is built
- Then `silver.biala_lista_taxpayer_hashes` holds: MF VAT white list: SHA-512 hashes (date + NIP + account, hashed `transformations` times) of active and exempt VAT taxpayers' accounts in the newest flat file; taxpayer_status active / exempt.

Evidence: warehouse/entity/biala_lista_taxpayer_hashes.sql, warehouse/models/bronze/sources.yml, ingestion/sources/mf_biala_lista.yaml

## SI-29 silver.bis_observations `observed`
- Given the newest accepted Bronze data of bis
- When Silver is built
- Then `silver.bis_observations` holds: BIS statistics from bronze.bis_observations (SDMX REST API, SDMX-CSV 2.0): newest version of each selection (entity) — cbpol (WS_CBPOL central bank policy rates, monthly, 1945-01 →), eer (WS_EER nominal and real effective exchange rates, broad and narrow basket, monthly, 1964-01 →), spp (WS_SPP residential property prices, nominal and real, index and y-o-y, quarterly, 1927-Q1 →), tc (WS_TC total credit to the non-financial sector by borrower and lender, quarterly, 1940-Q2 →), credit_gap (WS_CREDIT_GAP credit-to-GDP ratio, trend and gap, quarterly) and dsr (WS_DSR debt service ratios, quarterly, 1999-Q1 →). Grain: entity × series_key × time_period. Poland in every selection (Dev probe 43087048719, 11 Nov 2026: 371,000 observations).
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(series_key), not_null(freq), accepted_values(freq), not_null(ref_area), not_null(time_period), not_null(raw_sha256)
- And test `bis_gold_units` passes: BIS (#2861): gold.build_bis names the unit of every built series from macro poc_bis_measures; the BIS sends the unit as UNIT_MEASURE on the series. Fails with the series whose UNIT_MEASURE in silver.bis_observations is no longer the one the macro expects (a rebased index, a changed unit), so a unit …
- And test `bis_series_attributes` passes: BIS (#2763 review): the series attributes the BIS sends on rows without a period (WS_EER UNIT_MEASURE, WS_TC titles) are filled onto the series' observations in silver.bis_observations. Each series must carry one value per attribute; returns the series where the rows disagree …
- And test `bis_series_not_empty` passes: BIS (#2861): gold.build_bis joins silver.bis_observations to macro poc_bis_measures on the exact series code. If the BIS renames a code (or a selection stops carrying a series), the measure would lose its rows without any other test failing.

Evidence: warehouse/models/silver/bis/bis_observations.sql, warehouse/models/silver/bis/_bis.yml, ingestion/sources/bis.yaml

## SI-30 silver.budget_execution `observed`
- Given the newest accepted Bronze data of mf_state_budget
- When Silver is built
- Then `silver.budget_execution` holds: State budget execution, table 1 of the Ministry of Finance monthly reports (newest report of each year since 2018): one row per year × month × item × measure. measure execution_ytd = cumulative execution from January to month_end; plan = the budget act for the year (month_end null). Thousand zloty. item_key names the main lines (revenue, expenditure, balance = deficit (-) / surplus (+), eu_funds_result, financing, financing_domestic, financing_foreign); the other lines keep only their label and numbering.
- And these declared checks hold: unique, unique, not_null(budget_year), not_null(measure), accepted_values(measure), accepted_values(month_end), not_null(item_label), not_null(item_occurrence), accepted_values(item_key), not_null(value_thousand_pln), not_null(raw_sha256)

Evidence: warehouse/models/silver/mf_state_budget/budget_execution.sql, warehouse/models/silver/mf_state_budget/_mf_state_budget.yml, ingestion/sources/mf_state_budget.yaml

## SI-31 silver.cckp_era5_observations `observed`
- Given the newest accepted Bronze data of cckp_era5
- When Silver is built
- Then `silver.cckp_era5_observations` holds: ERA5 0.25-degree reanalysis aggregated by the World Bank Climate Change Knowledge Portal (register GL-036; licence cc_by_4_0_cckp_era5) over the land of each country and territory and of Poland's 16 first-level units (voivodeships): tas, mean air temperature in degC, and pr, precipitation total in mm, monthly and annual (annual pr = the year's total), as published; reanalysis estimates, not station observations or projections. A value that is not a number keeps value null, never 0. Grain: variable x aggregation x geocode x period_label.
- And these declared checks hold: unique, not_null(variable), accepted_values(variable), not_null(aggregation), accepted_values(aggregation), not_null(geocode), not_null(geo_level), accepted_values(geo_level), not_null(period_label), not_null(period_year), not_null(unit_code), accepted_values(unit_code), not_null(dataset_period), not_null(raw_sha256)
- And test `cckp_era5_observations_complete` passes: cckp_era5: every variable x aggregation holds at least 240 countries (246 in Dev probe 45810479823) and Poland's 16 first-level units; every series runs without a gap from 1950 to the last year of the dataset id, with 12 months a year (monthly) or one 'YYYY-07' key a year (annual); one dataset …

Evidence: warehouse/models/silver/cckp_era5/cckp_era5_observations.sql, warehouse/models/silver/cckp_era5/_cckp_era5.yml, ingestion/sources/cckp_era5.yaml

## SI-32 silver.ceidg_entry_counts `observed`
- Given the newest accepted Bronze data of ceidg
- When Silver is built
- Then `silver.ceidg_entry_counts` holds: CEIDG data warehouse API v3 (register PLG-014; licence unresolved, internal): counts of CEIDG entries (sole traders and the other entrepreneurs CEIDG registers) by area (PL, or the TERC code of the voivodeship of the business address) and status (_T = all), one snapshot per read day; entries as published, HTTP 204 for one status = no_match (0). Counts only: no entry, name, NIP or address is read into the platform. Grain: snapshot_date x area_code x status_code.
- And these declared checks hold: unique, not_null(snapshot_date), not_null(area_code), accepted_values(area_code), not_null(status_code), accepted_values(status_code), not_null(entries), not_null(answer_status), accepted_values(answer_status), not_null(raw_sha256)
- And test `ceidg_entry_counts_complete` passes: ceidg: every snapshot has all 102 area x status answers (Poland and 16 voivodeships x all statuses and five), and each area's all-status count is above 0 (Dev trial 46425866207: Poland 6,365,458, the smallest voivodeship 108,431).
- And test `ceidg_snapshots_in_silver` passes: ceidg: every read day in Bronze (bronze.ceidg_counts keeps every copy) yields a Silver snapshot. A copy the Silver model no longer reads (a changed version format) would otherwise drop its day silently; returns the day missing.

Evidence: warehouse/models/silver/ceidg/ceidg_entry_counts.sql, warehouse/models/silver/ceidg/_ceidg.yml, ingestion/sources/ceidg.yaml

## SI-33 silver.cepik_vehicle_registrations `observed`
- Given the newest accepted Bronze data of cepik
- When Silver is built
- Then `silver.cepik_vehicle_registrations` holds: CEPiK statistics workbooks on gov.pl (register PL-ENV-024): vehicles registered per month by voivodeship (16 voivodeships and the national total row, group_code 'polska') and by vehicle type (Poland), 2016 to the newest published month, from the newest copy of each yearly workbook. Grain: table_code x group_code x period_year x period_month. Blocks found by their header label and Polish month names, never by fixed cell positions; values as published (vehicles); an unpublished month is absent, never 0; a number right of a block's month columns keeps no month (cell_status 'outside_table', not in Gold, warning test cepik_outside_table_cells); check_status 'order_suspect' marks the voivodeship rows of a month whose values are printed in another order than the names (left out of Gold). Layout and trial run: see the model header and ingestion/sources/cepik.yaml.
- And these declared checks hold: unique, not_null(table_code), accepted_values(table_code), not_null(group_code), accepted_values(group_code), not_null(period_year), not_null(period_month), not_null(cell_status), accepted_values(cell_status), not_null(check_status), accepted_values(check_status), not_null(raw_sha256)
- And test `cepik_entities_in_silver` passes: cepik: every workbook in Bronze (entity vehicles_voivodeship_<year> / vehicles_type_<year>) yields Silver rows. A workbook whose header labels or month names the Silver model no longer finds would otherwise leave its year out silently; returns the entity without Silver rows.
- And test `cepik_outside_table_cells` passes: cepik: numbers printed to the right of a block's month columns (cell_status 'outside_table'), which belong to no month and are kept out of Gold. A warning, not an error: the producer's workbook of 26 Nov 2026 repeats September 2026 in an unheaded column; each run lists such cells so a change of …
- And test `cepik_vehicle_registrations_complete` passes: cepik: every month between the first and the last published month has all 17 areas (16 voivodeships and the national total 'polska') in the voivodeship table and at least one vehicle type in the type table.

Evidence: warehouse/models/silver/cepik/cepik_vehicle_registrations.sql, warehouse/models/silver/cepik/_cepik.yml, ingestion/sources/cepik.yaml

## SI-34 silver.cez_ari_weekly `observed`
- Given the newest accepted Bronze data of cez_ari
- When Silver is built
- Then `silver.cez_ari_weekly` holds: Centrum e-Zdrowia, "Raport o poradach ambulatoryjnych udzielonych z powodu ostrych infekcji układu oddechowego" (register PLS-039, dane.gov.pl dataset 3413, CC0 1.0), newest CSV file: medical events reported for acute respiratory infections (ari_events, the report's outpatient consultations) and all medical events (all_events), by ISO week (week_start = Monday), age group (18 groups, 0-4 to 85+) and powiat (4-digit TERYT code), weeks 2022-35 to 2024-37, frozen since the file of 16 Sep 2024. Counts as published (the register's "rates" are what the report derives; the file holds counts). Grain: period_label x age_group x area_code. Non-integer text is status unparsed with no value, never 0; a cell the file lacks (6 cells in 5 weeks) has no row, never 0. Trial run: see ingestion/sources/cez_ari.yaml.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(frequency), accepted_values(frequency), not_null(period_label), not_null(week_start), not_null(season), not_null(season_week), not_null(age_group), accepted_values(age_group), not_null(area_code), not_null(ari_events_status), accepted_values(ari_events_status) and 4 more
- And test `cez_ari_entities_in_silver` passes: cez_ari: every entity in Bronze (bronze.cez_ari_rows) yields Silver rows. A file the Silver model no longer reads (an entity renamed or left out of its filter) would otherwise drop the series silently; returns the entity missing.
- And test `cez_ari_weekly_complete` passes: cez_ari_weekly: every area code is a 4-digit TERYT powiat code, every week label is a real ISO week (its Monday gives the label back), every week names all 380 powiats and all 18 age groups and lacks at most 10 of the 6,840 cells, the weeks run without a gap, ARI events never exceed all medical …

Evidence: warehouse/models/silver/cez_ari/cez_ari_weekly.sql, warehouse/models/silver/cez_ari/_cez_ari.yml, ingestion/sources/cez_ari.yaml

## SI-35 silver.cez_care_values `observed`
- Given the newest accepted Bronze data of cez_care_reports
- When Silver is built
- Then `silver.cez_care_values` holds: Centrum e-Zdrowia, MZ-06 and MZ-11 statements (register PLS-040, dane.gov.pl datasets 2108, 3399, 3400, 4610, 20654): every published value of the thirteen tables, from the newest file of each entity (table x dataset). MZ-06 (health care of school pupils, by voivodeship and Poland, school years 2019/2020 to 2023/2024): school_nurses_primary, school_nurses_all. MZ-11 (outpatient care, report years 2019 to 2023): outpatient_forms (day and home care forms, by voivodeship), and by powiat: active_care_children, active_care_adults, conditions_children, conditions_adults (ICD-10 groups by age band), infant_checkups, infant_advice, preventive_exams, nurse_infant_visits, midwife_infant_visits, phc_declarations. Grain: entity x area_code x column_number (column_heading as published, heading_key guarded per table and position across years). Values as published; empty fields are not loaded.
- And these declared checks hold: unique, not_null(entity), not_null(table_code), accepted_values(table_code), not_null(report_form), accepted_values(report_form), not_null(dataset_id), not_null(report_year), not_null(period_label), not_null(area_code), not_null(area_level), accepted_values(area_level), not_null(column_number), not_null(column_heading) and 6 more
- And test `cez_care_reports_entities_in_silver` passes: cez_care_reports: every entity in Bronze (bronze.cez_care_reports_cells) yields Silver rows. A file whose heading row the Silver model does not find (a new label in its first column, two heading rows) would otherwise drop its table silently; returns the entity missing.
- And test `cez_care_values_complete` passes: cez_care_values: a table's column position has one heading (heading_key) in every report year, so the position is a guarded key; each dataset has one report year and all thirteen tables; each entity is one file with a Poland row; a powiat table names at least 370 powiats (380 in TERYT; the probe …

Evidence: warehouse/models/silver/cez_care_reports/cez_care_values.sql, warehouse/models/silver/cez_care_reports/_cez_care_reports.yml, ingestion/sources/cez_care_reports.yaml

## SI-36 silver.cez_covid_daily `observed`
- Given the newest accepted Bronze data of cez_open_data
- When Silver is built
- Then `silver.cez_covid_daily` holds: Centrum e-Zdrowia / Ministry of Health, COVID-19 daily reports (register PLS-038, dane.gov.pl dataset 2477, frozen): the archives of the daily reports by powiat and by voivodeship (one CSV per report day, 24 Nov 2020 to 16 Sep 2021: cases, cases per 10,000 residents, deaths with and without comorbidities, primary-care test orders, recoveries, persons in quarantine, tests by result) and the national history (3 Mar to 23 Nov 2020: new and cumulative cases, deaths, recoveries, active cases, quarantine, persons under surveillance). Grain: entity x area_code x report_date (the day of the report). A field missing from a member's layout or published empty is NULL, never 0; unparsed_cells counts non-empty fields that are not numbers. Trial run: see ingestion/sources/cez_open_data.yaml.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(member), not_null(report_date), not_null(area_level), accepted_values(area_level), not_null(area_code), not_null(unparsed_cells), not_null(raw_sha256), not_null(source_version)
- And test `cez_covid_daily_complete` passes: cez_covid_daily: the three entities are all there; every report day of the powiat archive has 380 powiats and Poland, every day of the voivodeship archive 16 voivodeships and Poland; the archives have no missing report day between their first and last, nor the national history; no field failed to …
- And test `cez_open_data_entities_in_silver` passes: cez_open_data: every entity in Bronze (bronze.cez_open_data_rows, bronze.cez_open_data_wide_rows) yields Silver rows. A file the Silver models no longer read (an entity renamed or left out of their filters) would otherwise drop its series silently; returns the entity missing.

Evidence: warehouse/models/silver/cez_open_data/cez_covid_daily.sql, warehouse/models/silver/cez_open_data/_cez_open_data.yml, ingestion/sources/cez_open_data.yaml

## SI-37 silver.cez_medicinal_products `observed`
- Given the newest accepted Bronze data of cez_registers
- When Silver is built
- Then `silver.cez_medicinal_products` holds: Medicinal products (human and veterinary) of the register of medicinal products on the export's day: names, form, strength, authorisation holder, procedure, authorisation number, validity and legal basis as published, and the product's ATC codes. Grain: product_id.
- And these declared checks hold: not_null(product_id), unique(product_id), not_null(state_date), not_null(product_type), accepted_values(product_type), not_null(procedure_type), accepted_values(procedure_type), not_null(atc_codes), not_null(raw_sha256)
- And test `cez_medicinal_products_complete` passes: cez_medicinal_products: one export (one file, one day), both product types present, and nearly every product (at least 90 %; 95.0 % on 29 Nov 2026) with an ATC code. One test per Silver model (it reads only this model); no rows at all is the source before its first load.
- And test `cez_registers_entities_in_silver` passes: cez_registers: every entity in Bronze yields Silver rows. A file the Silver models no longer read would otherwise drop its register silently; returns the entity missing.

Evidence: warehouse/models/silver/cez_registers/cez_medicinal_products.sql, warehouse/models/silver/cez_registers/_cez_registers.yml, ingestion/sources/cez_registers.yaml

## SI-38 silver.cez_pharmacies `observed`
- Given the newest accepted Bronze data of cez_registers
- When Silver is built
- Then `silver.cez_pharmacies` holds: Pharmacies of the register of pharmacies (general pharmacies, pharmacy points, hospital and company pharmacies, hospital pharmacy departments), every status, on the export's day: type, status, permit kind and dates, voivodeship code and powiat key, gmina, locality, TERC and SIMC as published. Grain: pharmacy_id.
- And these declared checks hold: not_null(pharmacy_id), unique(pharmacy_id), not_null(state_date), not_null(status), accepted_values(status), not_null(pharmacy_type), accepted_values(pharmacy_type), accepted_values(permit_kind), not_null(voivodeship_code), accepted_values(voivodeship_code), not_null(powiat_key), not_null(raw_sha256)
- And test `cez_pharmacies_complete` passes: cez_pharmacies: one export (one file, one day), the active pharmacies of all 16 voivodeships, and a powiat key for every pharmacy. One test per Silver model (it reads only this model); no rows at all is the source before its first load. Returns one row per failed rule.
- And test `cez_registers_entities_in_silver` passes: cez_registers: every entity in Bronze yields Silver rows. A file the Silver models no longer read would otherwise drop its register silently; returns the entity missing.

Evidence: warehouse/models/silver/cez_registers/cez_pharmacies.sql, warehouse/models/silver/cez_registers/_cez_registers.yml, ingestion/sources/cez_registers.yaml

## SI-39 silver.cez_prescriptions `observed`
- Given the newest accepted Bronze data of cez_open_data
- When Silver is built
- Then `silver.cez_prescriptions` holds: Centrum e-Zdrowia, pharmaceutical prescriptions issued in pharmacies (register PLS-037, dane.gov.pl dataset 3248), from the newest file of each entity: by voivodeship, month and fulfilment status (rx_voivodeship, from 2020-04, cumulative file renewed about monthly) and by ATC code and month, Poland (rx_atc, 2022-01 to 2023-05, frozen). Grain: entity x area_code x status_code x atc_code x period_start. Values as published; "<5" is value_status suppressed_lt5 with no value. Trial run: see ingestion/sources/cez_open_data.yaml.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(measure_code), accepted_values(measure_code), not_null(period_start), not_null(area_code), accepted_values(area_code), accepted_values(status_code), not_null(value_status), accepted_values(value_status), not_null(raw_sha256), not_null(source_version)
- And test `cez_open_data_entities_in_silver` passes: cez_open_data: every entity in Bronze (bronze.cez_open_data_rows, bronze.cez_open_data_wide_rows) yields Silver rows. A file the Silver models no longer read (an entity renamed or left out of their filters) would otherwise drop its series silently; returns the entity missing.
- And test `cez_prescriptions_complete` passes: cez_prescriptions: both entities are there, every month of the voivodeship file names all 16 voivodeships (the fulfilled prescriptions of each voivodeship are published every month), an ATC code is a letter and two letters or digits (the file has BE0 and QJ0 besides shapes like C09) or _EMPTY (the …

Evidence: warehouse/models/silver/cez_open_data/cez_prescriptions.sql, warehouse/models/silver/cez_open_data/_cez_open_data.yml, ingestion/sources/cez_open_data.yaml

## SI-40 silver.cez_vaccination_coverage `observed`
- Given the newest accepted Bronze data of cez_open_data
- When Silver is built
- Then `silver.cez_vaccination_coverage` holds: Centrum e-Zdrowia, residents vaccinated against COVID-19 per gmina (register PLS-038, dane.gov.pl dataset 2476, frozen; the newest daily report, 29 Mar 2022): population, persons with a first dose and fully vaccinated (all ages and six age bands) and the two shares in % of the population, as published. Grain: gmina_code x measure_code x age_group x snapshot_date. Trial run: see ingestion/sources/cez_open_data.yaml.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(snapshot_date), not_null(gmina_code), not_null(measure_code), accepted_values(measure_code), not_null(unit_code), accepted_values(unit_code), not_null(age_group), accepted_values(age_group), not_null(value_status), accepted_values(value_status), not_null(raw_sha256) and 1 more
- And test `cez_open_data_entities_in_silver` passes: cez_open_data: every entity in Bronze (bronze.cez_open_data_rows, bronze.cez_open_data_wide_rows) yields Silver rows. A file the Silver models no longer read (an entity renamed or left out of their filters) would otherwise drop its series silently; returns the entity missing.
- And test `cez_vaccination_coverage_complete` passes: cez_vaccination_coverage: one snapshot day; every gmina code has 7 digits and starts with its powiat code, which starts with its voivodeship code; every gmina has the 17 published values; one file (one raw_sha256).

Evidence: warehouse/models/silver/cez_open_data/cez_vaccination_coverage.sql, warehouse/models/silver/cez_open_data/_cez_open_data.yml, ingestion/sources/cez_open_data.yaml

## SI-41 silver.cez_vaccinations `observed`
- Given the newest accepted Bronze data of cez_open_data
- When Silver is built
- Then `silver.cez_vaccinations` holds: Centrum e-Zdrowia, vaccinations in pharmacies (register PLS-036, dane.gov.pl datasets 2592, 3010, 3021), from the newest file of each entity: persons vaccinated against COVID-19 in pharmacies by powiat and day (covid_persons, from 2021-07-01, cumulative file renewed about monthly), persons vaccinated against influenza in pharmacies by voivodeship and day (flu_persons, season 2022/23, frozen), and vaccinations and vaccinating staff by staff type and provider type per year, Poland (covid_vaccinations, flu_vaccinations, covid_staff, flu_staff; 2020 to 2023, frozen). Grain: entity x measure_code x area_code x staff_type x provider_type x period_start. Values as published; "<5" is value_status suppressed_lt5 with no value. Trial run: see ingestion/sources/cez_open_data.yaml.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(measure_code), accepted_values(measure_code), not_null(frequency), accepted_values(frequency), not_null(period_start), not_null(area_code), accepted_values(staff_type), accepted_values(provider_type), not_null(value_status), accepted_values(value_status), not_null(raw_sha256) and 1 more
- And test `cez_open_data_entities_in_silver` passes: cez_open_data: every entity in Bronze (bronze.cez_open_data_rows, bronze.cez_open_data_wide_rows) yields Silver rows. A file the Silver models no longer read (an entity renamed or left out of their filters) would otherwise drop its series silently; returns the entity missing.
- And test `cez_vaccinations_complete` passes: cez_vaccinations: the three entities are all there, a COVID-19 area code is a 4-digit TERYT powiat code, an influenza area is one of the 16 voivodeships, every staff-table year has the four measures on each row, and each entity's newest file is one file (one raw_sha256).

Evidence: warehouse/models/silver/cez_open_data/cez_vaccinations.sql, warehouse/models/silver/cez_open_data/_cez_open_data.yml, ingestion/sources/cez_open_data.yaml

## SI-42 silver.cez_wholesalers `observed`
- Given the newest accepted Bronze data of cez_registers
- When Silver is built
- Then `silver.cez_wholesalers` holds: Pharmaceutical wholesalers, consignment and customs warehouses of the register of wholesalers, every status, on the export's day: type, status, permit dates, voivodeship code, powiat, gmina, locality, TERC and SIMC as published. Grain: wholesaler_id.
- And these declared checks hold: not_null(wholesaler_id), unique(wholesaler_id), not_null(state_date), not_null(status), accepted_values(status), not_null(wholesaler_type), accepted_values(wholesaler_type), not_null(voivodeship_code), accepted_values(voivodeship_code), not_null(raw_sha256)
- And test `cez_registers_entities_in_silver` passes: cez_registers: every entity in Bronze yields Silver rows. A file the Silver models no longer read would otherwise drop its register silently; returns the entity missing.
- And test `cez_wholesalers_complete` passes: cez_wholesalers: one export (one file, one day) and at least one active wholesaler. One test per Silver model (it reads only this model); no rows at all is the source before its first load. Returns one row per failed rule.

Evidence: warehouse/models/silver/cez_registers/cez_wholesalers.sql, warehouse/models/silver/cez_registers/_cez_registers.yml, ingestion/sources/cez_registers.yaml

## SI-43 silver.cie_sio_graduates `observed`
- Given the newest accepted Bronze data of cie_sio
- When Silver is built
- Then `silver.cie_sio_graduates` holds: SIO graduates (register PLS-022), nine workbooks, 30 September 2010-2018 (graduates of the school year that ended that year): graduates and of which girls (sex_code T, F) by voivodeship (GUS id; 'PL' = the published Poland row), pupil category and school type (name as printed; SIO type id where printed, '_T' = the published 'Razem' column; 2018: id from the schools workbook by name, and the one Poland row is the grand total with category and type '_T'). Grain: period_year x area_code x pupil_category_code x school_type_name x sex_code.
- And these declared checks hold: unique, not_null(period_year), not_null(area_code), accepted_values(area_code), not_null(pupil_category_code), accepted_values(pupil_category_code), not_null(school_type_name), not_null(sex_code), accepted_values(sex_code), not_null(value), not_null(raw_sha256)
- And test `cie_sio_graduates_complete` passes: SIO graduates (models/silver/cie_sio/cie_sio_graduates.sql): every reference year 2010-2018 (nine workbooks) has graduates (sex T) in each of the three pupil categories for the 16 voivodeships and, 2010-2017, for Poland (the 2018 workbook prints Poland only as one grand total, pupil_category_code …

Evidence: warehouse/models/silver/cie_sio/cie_sio_graduates.sql, warehouse/models/silver/cie_sio/_cie_sio.yml, ingestion/sources/cie_sio.yaml

## SI-44 silver.cie_sio_schools `observed`
- Given the newest accepted Bronze data of cie_sio
- When Silver is built
- Then `silver.cie_sio_schools` holds: SIO schools and pupils (register PLS-022), school year 2018/2019 (30 September 2018): schools and institutions, pupils (with pre-school children and students) and two of-which counts, by voivodeship (GUS id), school type (SIO type id), pupil category, publicness and governing body. No Poland row is published. Grain: period_year x area_code x school_type_code x pupil_category_code x publicness x governing_body x measure_code.
- And these declared checks hold: unique, not_null(period_year), not_null(area_code), accepted_values(area_code), not_null(school_type_code), not_null(pupil_category_code), accepted_values(pupil_category_code), not_null(publicness), not_null(governing_body), not_null(measure_code), accepted_values(measure_code), not_null(value), not_null(raw_sha256)
- And test `cie_sio_schools_complete` passes: SIO schools and pupils (models/silver/cie_sio/cie_sio_schools.sql): the 2018 workbook has schools and pupils for all 16 voivodeships (no Poland row is published).

Evidence: warehouse/models/silver/cie_sio/cie_sio_schools.sql, warehouse/models/silver/cie_sio/_cie_sio.yml, ingestion/sources/cie_sio.yaml

## SI-45 silver.cie_sio_teachers `observed`
- Given the newest accepted Bronze data of cie_sio
- When Silver is built
- Then `silver.cie_sio_teachers` holds: SIO teachers (register PLS-022), newest teachers workbook of the cie.gov.pl archive: Poland at 30 September 2006-2018 and the 16 voivodeships at the last date, as persons (total, full-time, part-time) and full-time posts, by professional grade (stażysta, kontraktowy, mianowany, dyplomowany; 'Razem' = grade_code '_T'). Grain: reference_date x area_code x measure_code x grade_code. Found by header and label text; values as stored. Trial run: see ingestion/sources/cie_sio.yaml.
- And these declared checks hold: unique, not_null(reference_date), not_null(area_code), accepted_values(area_code), not_null(measure_code), accepted_values(measure_code), not_null(grade_code), accepted_values(grade_code), not_null(value), not_null(raw_sha256)
- And test `cie_sio_teachers_complete` passes: SIO teachers (models/silver/cie_sio/cie_sio_teachers.sql): Poland has 4 measures x 5 grades for every year from 2006 (the first in the workbook) to the last, and the voivodeship block has the same 20 cells for all 16 voivodeships in exactly the last year.

Evidence: warehouse/models/silver/cie_sio/cie_sio_teachers.sql, warehouse/models/silver/cie_sio/_cie_sio.yml, ingestion/sources/cie_sio.yaml

## SI-46 silver.companies_house_poland_origin `observed`
- Given the newest accepted Bronze data of companies_house
- When Silver is built
- Then `silver.companies_house_poland_origin` holds: Companies on the UK register whose country of origin is Poland, newest snapshot; one row per company number (checked by the loader: unique, not null), typed dates, registered office as post town and country. Completeness against Bronze and Gold: warehouse/tests/companies_house_poland_origin_complete.sql.
- And test `companies_house_poland_origin_complete` passes: Companies House (#1502): silver.companies_house_poland_origin is complete. Bronze holds the newest snapshot only and the loader writes Silver from that file, so the Silver rows equal the Bronze rows whose country of origin is POLAND, all from the Bronze file (raw_sha256), one row per company …

Evidence: warehouse/entity/companies_house_poland_origin.sql, warehouse/models/bronze/companies_house.yml, ingestion/sources/companies_house.yaml

## SI-47 silver.companies_house_snapshot_counts `observed`
- Given the newest accepted Bronze data of companies_house
- When Silver is built
- Then `silver.companies_house_snapshot_counts` holds: Companies on the register per snapshot by country of origin, company category and company status, with the number incorporated in the month the snapshot closes; one file per snapshot date, kept (monthly history). Grain snapshot_date × country_of_origin × company_category × company_status (checked by the loader). Completeness against Bronze and the build stage: warehouse/tests/companies_house_snapshot_counts_complete.sql.
- And test `companies_house_snapshot_counts_complete` passes: Companies House (#1502): silver.companies_house_snapshot_counts is complete. The counts of the snapshot Bronze holds add up to Bronze's rows (every company counted once); the grain snapshot_date × country_of_origin × company_category × company_status is unique, its keys other than the country …

Evidence: warehouse/entity/companies_house_snapshot_counts.sql, warehouse/models/bronze/companies_house.yml, ingestion/sources/companies_house.yaml

## SI-48 silver.crossref_funders `observed`
- Given the newest accepted Bronze data of crossref
- When Silver is built
- Then `silver.crossref_funders` holds: Crossref Funder Registry entries located in Poland. Grain: funder_id (registry id, funder_doi 10.13039/<id>).
- And these declared checks hold: not_null(funder_id), unique(funder_id), not_null(name), not_null(location), accepted_values(location), not_null(raw_sha256)
- And test `crossref_funders_complete` passes: Crossref Funder Registry entries located in Poland: Silver holds every entry the registry reports (one page, total-results) and at least 100 (183 on 12 Nov 2026), so a lost page or a changed location filter fails here.

Evidence: warehouse/models/silver/crossref/crossref_funders.sql, warehouse/models/silver/crossref/_crossref.yml, ingestion/sources/crossref.yaml

## SI-49 silver.crossref_works_pl_counts `observed`
- Given the newest accepted Bronze data of crossref
- When Silver is built
- Then `silver.crossref_works_pl_counts` holds: Crossref (metadata usable for any purpose, abstracts excluded; none is requested) counts of the works whose deposited affiliation text names Poland or Polska (lower bound; can match foreign addresses). Grain: entity × facet × facet_value (works_pl_by_year: total and works per publication year; works_pl_<year>, from FIRST_YEAR of ingestion/to_landing/crossref/: total and works by type, publisher and funder of that year). Only works whose publisher deposits affiliations can be counted.
- And these declared checks hold: unique, not_null(entity), not_null(facet), accepted_values(facet), not_null(publication_year), not_null(works), not_null(raw_sha256)
- And test `crossref_works_pl_counts_complete` passes: Crossref works with affiliation text naming Poland or Polska: every year from the first yearly request (FIRST_YEAR in ingestion/to_landing/crossref/, the one place the year is kept; here read from the landed works_pl_<year> entities) to the newest has its own request with a total and a type …

Evidence: warehouse/models/silver/crossref/crossref_works_pl_counts.sql, warehouse/models/silver/crossref/_crossref.yml, ingestion/sources/crossref.yaml

## SI-50 silver.dane_gov_pl_dataset_categories `observed`
- Given the newest accepted Bronze data of dane_gov_pl
- When Silver is built
- Then `silver.dane_gov_pl_dataset_categories` holds: dane.gov.pl catalogue via data.europa.eu (register PLG-030, #3263): the EU data themes of each dataset of silver.dane_gov_pl_datasets (the record kept there). Grain: dataset_number x category_code (the theme's id, else the end of its data-theme URI, as published; listings = how often the record lists it). A dataset without a theme has no row.
- And these declared checks hold: unique, not_null(dataset_number), not_null(category_code), accepted_values(category_code), not_null(raw_sha256)
- And test `dane_gov_pl_dataset_categories_complete` passes: dane_gov_pl (PLG-030): the theme table is not empty and comes from one Landing file. One test per Silver model (it reads no other model).

Evidence: warehouse/models/silver/dane_gov_pl/dane_gov_pl_dataset_categories.sql, warehouse/models/silver/dane_gov_pl/_dane_gov_pl.yml, ingestion/sources/dane_gov_pl.yaml

## SI-51 silver.dane_gov_pl_datasets `observed`
- Given the newest accepted Bronze data of dane_gov_pl
- When Silver is built
- Then `silver.dane_gov_pl_datasets` holds: dane.gov.pl open-data catalogue as harvested by data.europa.eu (register PLG-030, #3263; search API of data.europa.eu, catalogue dane-gov-pl; metadata CC0): one row per dane.gov.pl dataset of the newest landed catalogue. Grain: dataset_number (the dane.gov.pl dataset number). Several harvest records of one number are versions of the dataset (a changed slug): the newest by modified, then by the harvest record's modified, is kept and harvest_records counts them; a tie fails the build. Title, publisher (dane.gov.pl institution number, name, type), periodicity, high-value flag, issued and modified, the harvest record's times, the number of themes and of distributions. History: modified from 2017; the trial run id and counts are in ingestion/sources/dane_gov_pl.yaml.
- And these declared checks hold: not_null(dataset_number), unique(dataset_number), not_null(dataset_id), unique(dataset_id), not_null(modified_at), not_null(modified_on), accepted_values(periodicity_code), accepted_values(publisher_type), not_null(country_code), accepted_values(country_code), not_null(harvest_records), not_null(distribution_count), not_null(raw_sha256)
- And test `dane_gov_pl_datasets_complete` passes: dane_gov_pl (PLG-030): Silver holds datasets from exactly one Landing file, and every Bronze line is accounted for (each kept row counts its harvest records, so their sum reaches the highest line number). One test per Silver model (it reads no other model).

Evidence: warehouse/models/silver/dane_gov_pl/dane_gov_pl_datasets.sql, warehouse/models/silver/dane_gov_pl/_dane_gov_pl.yml, ingestion/sources/dane_gov_pl.yaml

## SI-52 silver.dane_gov_pl_distribution_months `observed`
- Given the newest accepted Bronze data of dane_gov_pl
- When Silver is built
- Then `silver.dane_gov_pl_distribution_months` holds: dane.gov.pl catalogue via data.europa.eu (register PLG-030, #3263): the distributions (resources) of each dataset of silver.dane_gov_pl_datasets counted by the month of their own last modification and their format, with the sum of the published byte sizes. Grain: dataset_number x modified_month x format_code ('_U' = no format given). The per-distribution rows (about 670,000, growing by about 45,000 a month) stay in bronze.dane_gov_pl_distributions; distributions without a modification time are only in distribution_count of the dataset.
- And these declared checks hold: unique, not_null(dataset_number), not_null(modified_month), not_null(format_code), accepted_values(format_code), not_null(distributions), not_null(raw_sha256)
- And test `dane_gov_pl_distribution_months_complete` passes: dane_gov_pl (PLG-030): the distribution table is not empty, comes from one Landing file, every row counts at least one distribution and never more sized distributions than distributions. One test per Silver model (it reads no other model).

Evidence: warehouse/models/silver/dane_gov_pl/dane_gov_pl_distribution_months.sql, warehouse/models/silver/dane_gov_pl/_dane_gov_pl.yml, ingestion/sources/dane_gov_pl.yaml

## SI-53 silver.dbw_observations `observed`
- Given the newest accepted Bronze data of gus_dbw
- When Silver is built
- Then `silver.dbw_observations` holds: GUS DBW observations, typed ids (indicator, cross-section, dimension/position pairs 1–9, period, presentation, year, flags) and value (decimal comma → double); one file per bulk file (raw_sha256 = its Landing file). Labels come from the DBW dictionaries.

Evidence: warehouse/entity/dbw_observations.sql, warehouse/models/bronze/sources.yml, ingestion/sources/gus_dbw.yaml

## SI-54 silver.ecb_observations `observed`
- Given the newest accepted Bronze data of ecb
- When Silver is built
- Then `silver.ecb_observations` holds: ECB Data Portal observations (SDMX csvdata) from bronze.ecb_observations: newest version of every selection of ingestion/sources/ecb.yaml. EXR euro reference rates (daily from 1999-01-04, 44 currencies, and the ECB's monthly averages), FM key ECB rates (change dates from 1999-01-01), EST euro short-term rate (from 2019-10-01), HICP annual rates (COICOP 2018, 1986-01 to 2026-10; PL from 1997-01) and the discontinued ICP (to 2025-12), IRS long-term interest rates for convergence purposes (1983-05 to 2026-10; PL from 2001-01), BSI euro area monetary aggregates (1980-01 to 2026-09). 322,020 rows (Dev trial 43099368908; exr_monthly 12,373 rows, 1999-01 to 2026-10). Grain: dataflow × series_key × time_period.
- And these declared checks hold: unique, not_null(entity), not_null(dataflow), not_null(series_key), not_null(freq), accepted_values(freq), not_null(time_period), not_null(period_start), not_null(raw_sha256)

Evidence: warehouse/models/silver/ecb/ecb_observations.sql, warehouse/models/silver/ecb/_ecb.yml, ingestion/sources/ecb.yaml

## SI-55 silver.edstats_pisa `observed`
- Given the newest accepted Bronze data of world_bank_edstats
- When Silver is built
- Then `silver.edstats_pisa` holds: OECD PISA country mean scores (reading, mathematics, science; both sexes, female, male) as republished by the World Bank Education Statistics database (CC BY 4.0) from bronze.edstats_observations, every economy and aggregate the World Bank lists, assessment years 2000-2018 (PISA 2022 not republished yet). Grain: entity × indicator_id × country_id × year. History and trial run in the PR.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(indicator_id), not_null(sex_code), accepted_values(sex_code), not_null(country_id), not_null(year), not_null(raw_sha256)

Evidence: warehouse/models/silver/world_bank_edstats/edstats_pisa.sql, warehouse/models/silver/world_bank_edstats/_world_bank_edstats.yml, ingestion/sources/world_bank_edstats.yaml

## SI-56 silver.eea_ghg_inventory `observed`
- Given the newest accepted Bronze data of eea
- When Silver is built
- Then `silver.eea_ghg_inventory` holds: EEA greenhouse gas inventory, GovReg (national emissions reported to the UNFCCC and to the EU under the Governance Regulation; EEA, CC BY 4.0), from bronze.eea_ghg_inventory: the newest version of the dataset, one row per country (ISO 3166-1 alpha-2 and alpha-3 as published, EU aggregates included) × reporting format × pollutant × sector (CRF/IPCC code and parent) × year, emissions in the published unit (Gg or Gg CO2 equivalent) with the notation key. Grain: country_code × format_name × pollutant_name × sector_code × year. History and trial run in the PR.
- And these declared checks hold: unique, not_null(country_code), not_null(format_name), not_null(pollutant_name), not_null(sector_code), not_null(year), not_null(raw_sha256)

Evidence: warehouse/models/silver/eea/eea_ghg_inventory.sql, warehouse/models/silver/eea/_eea.yml, ingestion/sources/eea.yaml

## SI-57 silver.eli_pl_acts `observed`
- Given the newest accepted Bronze data of eli_pl
- When Silver is built
- Then `silver.eli_pl_acts` holds: ELI Poland (register PLG-026): one row per act published in Dziennik Ustaw (DU) or Monitor Polski (MP), metadata only. Grain: eli_id, which encodes journal / year / issue (volume, 'Nr') / position, so the act's address journal x year x volume x position is unique too. Position alone is not unique within a journal year before 2012, when acts were cited by issue and position: the API lists two or three different acts (distinct ELI ids, issues and titles) under one position in Monitor Polski 1946 (positions 45, 90, 91, 92, 95, 96, 97, 98, 170) and 2000 (469); all are kept, none is picked (Dev trial 43856642960). Title, type and status as published, promulgation and announcement dates (the API gives no promulgation date for many older acts), text flags; acts_listed = the journal's act count on /eli/acts. History and trial run: ingestion/sources/eli_pl.yaml.
- And these declared checks hold: unique, not_null(eli_id), unique(eli_id), not_null(publisher), accepted_values(publisher), not_null(year), not_null(volume), not_null(position), not_null(act_type), accepted_values(act_type), not_null(status), accepted_values(status), not_null(raw_sha256)
- And test `eli_pl_acts_complete` passes: eli_pl (PLG-026): the acts of each journal match the count /eli/acts lists, within 0.5% (older years are read again only every fourth week, so a few acts added to an old year can be missing until then); a journal year not landed, or rows the decoder dropped, fail here.

Evidence: warehouse/models/silver/eli_pl/eli_pl_acts.sql, warehouse/models/silver/eli_pl/_eli_pl.yml, ingestion/sources/eli_pl.yaml

## SI-58 silver.entsog_physical_flow `observed`
- Given the newest accepted Bronze data of entsog
- When Silver is built
- Then `silver.entsog_physical_flow` holds: ENTSOG Transparency Platform (licence unresolved: internal only) from bronze.entsog_operational_data: daily physical gas flows of GAZ-SYSTEM (operator PL-TSO-0002) per point and direction, every gas day the API serves (rolling window of about five years, from 1 January 2021). Grain: operator_key × point_key × direction_key × indicator × period_type × period_from (one gas day). value_kwh_d in kWh/d as published; null when the record is isNA or empty (never 0). flow_status Provisional or Confirmed (null on isNA records); last_update_utc is the record's lastUpdateDateTime. gas_day = date of period_from in WET (tests/entsog_gas_days.sql). Newest Landing copy (ingested_at) of each gas month, then the newest lastUpdateDateTime per key; ties stay and fail the unique test.
- And these declared checks hold: unique, not_null(operator_key), not_null(point_key), not_null(direction_key), accepted_values(direction_key), not_null(indicator), accepted_values(indicator), not_null(period_type), accepted_values(period_type), not_null(period_from), not_null(gas_day), accepted_values(unit), accepted_values(flow_status), not_null(raw_sha256)
- And test `entsog_gas_day_final` passes: entsog (gold.build_entsog): a daily sum holds only gas days that have ended. GAZ-SYSTEM publishes running values during the gas day (review of #3124: at 03:39 UTC on 16 Nov the trial held gas day 15 Nov, which ran to 05:00 UTC, as complete), so every Silver value behind a daily row, in its scope …
- And test `entsog_gas_days` passes: entsog (silver.entsog_physical_flow): every record is one gas day. periodFrom starts at 03:00, 04:00 or 05:00 WET (Dev probe 43320099570: 05:00 at most points, 03:00 or 04:00 at some), and periodTo is on the next date, so gas_day = the date of periodFrom.
- And test `entsog_physical_flow_complete` passes: entsog (silver.entsog_physical_flow): no gas day is missing inside a series. Every gas day between an operator's first and last day with a value has records, and every point-direction has a record on each day between its own first and last record (points start and stop mid-month: Vyrava 2022-11-12, …

Evidence: warehouse/models/silver/entsog/entsog_physical_flow.sql, warehouse/models/silver/entsog/_entsog.yml, ingestion/sources/entsog.yaml

## SI-59 silver.entsog_points `observed`
- Given the newest accepted Bronze data of entsog
- When Silver is built
- Then `silver.entsog_points` holds: ENTSOG point dimension from silver.entsog_physical_flow. Grain: operator_key × point_key × direction_key. Newest label, the API's own point type (pointType, idPointType), the operator's item identifier, first and last gas day, days with a value; reports_flows = false for points published only as isNA (virtual and trading points). raw_sha256 is the answer of the point's newest gas day.
- And these declared checks hold: unique, not_null(operator_key), not_null(point_key), not_null(direction_key), accepted_values(direction_key), not_null(point_label), not_null(raw_sha256)
- And test `entsog_point_groups` passes: entsog: every point-direction that publishes a physical flow is in the reviewed group list (macros/sources/entsog.sql, poc_entsog_point_groups). An unlisted point goes to the Gold group 'unmapped' (it still counts in the entry and exit totals); this warning names it so the list is extended with a …
- And test `entsog_points_complete` passes: entsog (silver.entsog_points): every point-direction that publishes a physical flow has a label and the API's own point type (the Gold point groups are reviewed against it), and its span holds at least one day with a value.

Evidence: warehouse/models/silver/entsog/entsog_points.sql, warehouse/models/silver/entsog/_entsog.yml, ingestion/sources/entsog.yaml

## SI-60 silver.epo_statistics_counts `observed`
- Given the newest accepted Bronze data of epo_statistics
- When Silver is built
- Then `silver.epo_statistics_counts` holds: EPO patent statistics (register EX-004), EPO Technology Dashboard workbooks: European patent applications and granted European patents by country of residence of the first-named applicant (ISO 3166-1 alpha-2 as published), by field of technology (35 WIPO IPC concordance fields and 'Unclassified', all origins), by field and country (named in the header) for each year, and Poland's applications by NUTS 2 region; 2016-2025 in the 2025 edition. Grain: edition x table_code x area_label x field_name (null = all fields) x period_year; every landed edition is kept (editions overlap in years; Gold takes the newest). Residual rows and columns ('Not classified', 'Other countries', 'Unclassified', 'Total') kept as published. Counts as published; empty cells kept with a null value and cell_status. History, counts and trial run: ingestion/sources/epo_statistics.yaml.
- And these declared checks hold: unique, not_null(entity), not_null(edition), not_null(table_code), accepted_values(table_code), not_null(indicator), accepted_values(indicator), not_null(unit_code), accepted_values(unit_code), not_null(area_label), accepted_values(sector_name), accepted_values(field_name), not_null(period_year), not_null(cell_status) and 2 more
- And test `epo_statistics_counts_complete` passes: EPO patent statistics (silver.epo_statistics_counts): proves each edition's workbooks were read as published, from the model alone. Returns edition x table x year x problem for: a table of the selection missing from an edition; a year without its 'Total' row (country and region tables) or without …

Evidence: warehouse/models/silver/epo_statistics/epo_statistics_counts.sql, warehouse/models/silver/epo_statistics/_epo_statistics.yml, ingestion/sources/epo_statistics.yaml

## SI-61 silver.eurostat_codes `observed`
- Given the newest accepted Bronze data of eurostat
- When Silver is built
- Then `silver.eurostat_codes` holds: Eurostat code lists (GEO, UNIT, NACE_R2 …) deduplicated across datasets: one row per agency, code list, version and code, with parent code and en/de/fr labels.
- And these declared checks hold: unique, not_null(code)
- And test `eurostat_nuts_pl_listed` passes: A Polish NUTS code of Eurostat's GEO code list that seed nuts_pl (D47) does not list: the map leaves it unmatched ('_X', code kept). Eurostat added a code (a new NUTS version), so the seed needs a row. PLR (Southern polar regions) is an aggregate that only begins like Poland (poc_dim_geography).

Evidence: warehouse/models/silver/eurostat/eurostat_codes.sql, warehouse/models/silver/eurostat/_eurostat.yml, ingestion/sources/eurostat.yaml

## SI-62 silver.eurostat_dataflows `observed`
- Given the newest accepted Bronze data of eurostat
- When Silver is built
- Then `silver.eurostat_dataflows` holds: One row per Eurostat dataflow (dataset) from the newest structure message that defines it (bulk ESTAT_ALL_DATAFLOW or per-dataset): English name and description, data structure reference, last data/structure update annotations.
- And these declared checks hold: not_null(dataset_id), unique(dataset_id)

Evidence: warehouse/models/silver/eurostat/eurostat_dataflows.sql, warehouse/models/silver/eurostat/_eurostat.yml, ingestion/sources/eurostat.yaml

## SI-63 silver.eurostat_dimensions `observed`
- Given the newest accepted Bronze data of eurostat
- When Silver is built
- Then `silver.eurostat_dimensions` holds: Dimensions of each Eurostat dataset (newest structure): position, concept, and the code list and version enumerating it (join to eurostat_codes). One row per dataset and dimension.
- And these declared checks hold: unique, not_null(dataset_id)

Evidence: warehouse/models/silver/eurostat/eurostat_dimensions.sql, warehouse/models/silver/eurostat/_eurostat.yml, ingestion/sources/eurostat.yaml

## SI-64 silver.eurostat_observations `observed`
- Given the newest accepted Bronze data of eurostat
- When Silver is built
- Then `silver.eurostat_observations` holds: Eurostat observations, typed: freq, unit, geo as published, time_period in SDMX format, value (null for ':' or empty), status flags, the other series dimensions in breakdown_dimensions / breakdown_codes; one file per dataset (raw_sha256 = its Landing file).

Evidence: warehouse/entity/eurostat_observations.sql, warehouse/models/bronze/sources.yml, ingestion/sources/eurostat.yaml

## SI-65 silver.faostat_observations `observed`
- Given the newest accepted Bronze data of faostat
- When Silver is built
- Then `silver.faostat_observations` holds: FAOSTAT (FAO, CC BY 4.0 with FAO's additional terms) from bronze.faostat_observations: the newest copy of each bulk domain file (entity) — emissions_totals (GT: agrifood systems emissions, emissions totals, by item = sector and element = gas or CO2eq) and land_use (RL: land use categories), every area and year FAO publishes: 1961-2024, some GT items to 2050 as published (2,920,278 rows, Dev trial 43159213097). Grain: entity × area_code × item_code × element_code × year × source_code (source_code '_Z' in domains without sources). Values in the published unit.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(area_code), not_null(item_code), not_null(element_code), not_null(year), not_null(source_code), not_null(unit), not_null(is_projection), not_null(raw_sha256)

Evidence: warehouse/models/silver/faostat/faostat_observations.sql, warehouse/models/silver/faostat/_faostat.yml, ingestion/sources/faostat.yaml

## SI-66 silver.findex_observations `observed`
- Given the newest accepted Bronze data of world_bank_findex
- When Silver is built
- Then `silver.findex_observations` holds: Global Findex Database (country level) of the newest edition: one row per economy or aggregate × survey year (2011, 2014, 2017, 2021, 2022, 2024) × population group (group / group_value: all, gender, age, income, education, labour force, urbanicity) × indicator; value as a share 0-1. Aggregates are World Bank regions and income groups; no EU aggregate.
- And these declared checks hold: unique, not_null(economy_code), not_null(year), not_null(group_name), not_null(group_value), not_null(indicator), not_null(raw_sha256)

Evidence: warehouse/models/silver/world_bank_findex/findex_observations.sql, warehouse/models/silver/world_bank_findex/_world_bank_findex.yml, ingestion/sources/world_bank_findex.yaml

## SI-67 silver.gddkia_gpr_sdrr `observed`
- Given the newest accepted Bronze data of gddkia_gpr
- When Silver is built
- Then `silver.gddkia_gpr_sdrr` holds: GDDKiA traffic census GPR (register PL-ENV-022), table 2: average annual daily traffic (SDRR, vehicles per day) per measured section and vehicle class of national roads (dk) and voivodeship roads (dw), editions 2020/21 and 2025. Grain: edition_code x road_class x section_code x vehicle_class. Columns found by header text (gddkia_gpr_sdrr.sql); value as published, '-' = not_measured without a value; the 2020/21 dk erratum replaces its 21 sections (from_erratum). Trial run: see ingestion/sources/gddkia_gpr.yaml.
- And these declared checks hold: unique, not_null(edition_code), accepted_values(edition_code), not_null(road_class), accepted_values(road_class), not_null(section_code), not_null(voivodeship_code), accepted_values(voivodeship_code), not_null(length_km), not_null(vehicle_class), accepted_values(vehicle_class), not_null(value_status), accepted_values(value_status), not_null(raw_sha256)
- And test `gddkia_gpr_entities_in_silver` passes: gddkia_gpr: every file in Bronze (entity gpr<edition>_<dk|dw>_<table>[_errata]) yields Silver rows. A file whose header texts the Silver model no longer finds would otherwise leave its table out silently; returns the entity without Silver rows.
- And test `gddkia_gpr_sdrr_complete` passes: GDDKiA traffic census GPR (models/silver/gddkia_gpr/gddkia_gpr_sdrr.sql): a column role that stops matching, a file that is not read or a vehicle class put in the wrong column fails here. Rows returned = problems: (1) each of the four tables (2020/21 and 2025, dk and dw) holds at least 2,000 …

Evidence: warehouse/models/silver/gddkia_gpr/gddkia_gpr_sdrr.sql, warehouse/models/silver/gddkia_gpr/_gddkia_gpr.yml, ingestion/sources/gddkia_gpr.yaml

## SI-68 silver.gddkia_mop_rest_areas `observed`
- Given the newest accepted Bronze data of gddkia_mop
- When Silver is built
- Then `silver.gddkia_mop_rest_areas` holds: GDDKiA "Tabela MOP istniejące" (register PL-ENV-023): existing rest areas (MOP) and parkings on national roads, one row per listed rest area of each landed monthly edition. Grain: entity (edition mop_<yyyy>_<mm>) x lp (the producer's row number of that edition). Columns found by header text; values as published (closed lists as in the September 2026 edition); road class, number, chainage, direction and x/y as published text; the manager's name only for GDDKiA, "Prywatny" and companies (manager_kind). Trial run: see ingestion/sources/gddkia_mop.yaml.
- And these declared checks hold: unique, not_null(entity), not_null(edition_month), not_null(lp), not_null(voivodeship_name), accepted_values(voivodeship_name), accepted_values(manager_kind), not_null(current_category), accepted_values(current_category), accepted_values(target_category), not_null(raw_sha256)
- And test `gddkia_mop_entities_in_silver` passes: gddkia_mop: every edition in Bronze yields Silver rows. An edition whose header texts the Silver model no longer finds would otherwise leave its month out silently; returns the edition without Silver rows.
- And test `gddkia_mop_rest_areas_complete` passes: GDDKiA rest areas (models/silver/gddkia_mop/gddkia_mop_rest_areas.sql): a column role that stops matching or rows that are not read fail here. Rows returned = problems, per edition: (1) at least 300 rest areas (424 in the September 2026 edition, Dev trial 45829412455); (2) Lp.

Evidence: warehouse/models/silver/gddkia_mop/gddkia_mop_rest_areas.sql, warehouse/models/silver/gddkia_mop/_gddkia_mop.yml, ingestion/sources/gddkia_mop.yaml

## SI-69 silver.gdelt_daily `observed`
- Given the newest accepted Bronze data of gdelt
- When Silver is built
- Then `silver.gdelt_daily` holds: GDELT DOC 2.0 API timelines (register CD-030; unrestricted use with citation) of each topic query in seed topic_signal, as published: mode volraw (value = matching articles, norm = all articles GDELT monitored that day) and mode tone (value = average tone). The newest landed copy of a point wins. Grain: topic_key x mode x day; one point a day (the timestamp is midnight, tests/gdelt_daily_complete.sql). source_country is the query's sourcecountry filter (FIPS 10-4). Read by silver.topic_volume and the per-block Gold load (gold.gdelt_observations). Trial run: see ingestion/sources/gdelt.yaml.
- And these declared checks hold: unique, not_null(entity), not_null(topic_key), relationships(topic_key), not_null(mode), accepted_values(mode), not_null(day), not_null(date_text), not_null(last_point_of_file), not_null(source_version), not_null(raw_sha256)
- And test `gdelt_daily_complete` passes: gdelt_daily: every point is a day (timestamp at midnight, so one point a day and no day taken from a finer timeline), every value is a number (the API has no marker for a missing value: text that is not a number is a change of the format), every volraw point has its norm and no tone point has one, …
- And test `gdelt_entities_in_silver` passes: gdelt: every entity in Bronze (bronze.gdelt_timeline) yields Silver rows in gdelt_daily. A file the Silver model no longer reads would otherwise drop the series silently; returns the entity missing.

Evidence: warehouse/models/silver/gdelt/gdelt_daily.sql, warehouse/models/silver/gdelt/_gdelt.yml, ingestion/sources/gdelt.yaml

## SI-70 silver.gdos_crfop_protected_areas `observed`
- Given the newest accepted Bronze data of gdos_crfop
- When Silver is built
- Then `silver.gdos_crfop_protected_areas` holds: GDOŚ Central Register of Nature Protection Forms, CRFOP (register PL-ENV-017; licence cc0_gdos_crfop, dane.gov.pl dataset 471): the forms of nature protection of the newest export of each of the eight forms in the dataset (export of 4 Feb 2026: Natura 2000 sites, national and landscape parks, nature reserves, protected landscape areas, documentation sites, nature-landscape complexes, ecological sites; no nature monuments, no geometry), with the number of legal acts and the newest act publication date. Map data are not a legal determination of the boundaries (GDOŚ). Dev trial 48410499094: 11,362 forms, 31,593 Bronze rows (one per legal act), created 1932-06-01 to 2026-02-03; area published as 0.0000 on 96 forms is NULL (not stated). Grain: fop_id.
- And these declared checks hold: not_null(fop_id), unique(fop_id), not_null(inspire_id), unique(inspire_id), not_null(form_group), accepted_values(form_group), not_null(form_type), accepted_values(form_type), accepted_values(natura2000_directive), not_null(legal_acts), not_null(raw_sha256)

Evidence: warehouse/models/silver/gdos_crfop/gdos_crfop_protected_areas.sql, warehouse/models/silver/gdos_crfop/_gdos_crfop.yml, ingestion/sources/gdos_crfop.yaml

## SI-71 silver.gem_observations `observed`
- Given the newest accepted Bronze data of world_bank_gem
- When Silver is built
- Then `silver.gem_observations` holds: World Bank Global Economic Monitor (CC BY 4.0) from bronze.gem_observations: every series of API source 15 (36) for every economy it lists (countries and the World Bank's groups), every period the API returns (annual, quarterly, monthly codes, frequency A/Q/M), from the newest file of each series × country group (#2904); a series × economy that no grouped file holds yet comes from the first build's file (EU27 members), never mixed. Grain: series_code × country_code × time_code. Annual rows of the current year (and quarterly rows of an unfinished year) are GEM's partial-year values as published; Gold leaves out periods that had not ended on the version day. tests/world_bank_gem_series.sql checks that every series of the curated stage (poc_world_bank_gem_series) is in Silver at the frequency it builds.
- And these declared checks hold: unique, not_null(series_code), not_null(country_code), not_null(time_code), not_null(frequency), accepted_values(frequency), not_null(period_start), not_null(raw_sha256)
- And test `world_bank_gem_series` passes: World Bank GEM: every series of the curated Gold stage (macro poc_world_bank_gem_series) must be in Silver at the frequency the stage builds, so a renamed or dropped series fails here instead of leaving a block empty.

Evidence: warehouse/models/silver/world_bank_gem/gem_observations.sql, warehouse/models/silver/world_bank_gem/_world_bank_gem.yml, ingestion/sources/world_bank_gem.yaml

## SI-72 silver.gios_air_archive_stations `observed`
- Given the newest accepted Bronze data of gios_air_quality
- When Silver is built
- Then `silver.gios_air_archive_stations` holds: GIOŚ air-quality stations of the yearly archive's metadata workbook (register PL-ENV-010, #3119), sheet STACJE: every station since 2000, closed ones too. Grain: station_code (current code); a station on two workbook rows that differ only in old codes is one row (workbook_rows 2), other differences fail the build. old_station_codes as published (codes used by older year files), opening and closing dates, type, voivodeship (upper case), WGS84. The verified values are silver.gios_air_archive_values (entity table). Trial run: docs/sources/gios_air_quality.md.
- And these declared checks hold: not_null(station_code), unique(station_code), not_null(voivodeship), accepted_values(voivodeship), not_null(raw_sha256)
- And test `gios_air_archive_stations_complete` passes: GIOŚ archive stations (silver.gios_air_archive_stations): the metadata workbook lists at least 1,000 stations of all 16 voivodeships (1,148 in the workbook of Nov 2026, Dev probe 45747293591). A truncated or re-shaped sheet fails here.

Evidence: warehouse/models/silver/gios_air_quality/gios_air_archive_stations.sql, warehouse/models/silver/gios_air_quality/_gios_air_quality.yml, ingestion/sources/gios_air_quality.yaml

## SI-73 silver.gios_air_archive_values `observed`
- Given the newest accepted Bronze data of gios_air_quality
- When Silver is built
- Then `silver.gios_air_archive_values` holds: Yearly archive of verified measurements (#3119), one file per year entity archive_<year>: one row per non-empty value cell of every workbook of the year's ZIP (member, sheet row and column), with the column's header attributes (station code, indicator, averaging time, and from the newer layout unit and sensor code), the period as the Excel serial number read_xlsx prints and the value as text.
- And test `gios_air_archive_values_complete` passes: GIOŚ verified archive values (silver.gios_air_archive_values, written per year file by the loader, #3119): the years held form one unbroken run (the loader works newest first, so a load stopped by its time budget leaves the oldest years out, never a gap), and every year holds hourly NO2 values …

Evidence: warehouse/entity/gios_air_archive_values.sql, warehouse/models/bronze/gios_air_quality.yml, ingestion/sources/gios_air_quality.yaml

## SI-74 silver.gios_air_hourly `observed`
- Given the newest accepted Bronze data of gios_air_quality
- When Silver is built
- Then `silver.gios_air_hourly` holds: Hourly values, grain sensor_id × measured_at (local time as published), newest pass per key, value null when the API gives none, validation_status 'provisional'; entity = measurement day.

Evidence: warehouse/entity/gios_air_hourly.sql, warehouse/models/bronze/gios_air_quality.yml, ingestion/sources/gios_air_quality.yaml

## SI-75 silver.gios_air_sensors `observed`
- Given the newest accepted Bronze data of gios_air_quality
- When Silver is built
- Then `silver.gios_air_sensors` holds: GIOŚ air quality sensors (register PL-ENV-010) from the sensor lists of the daily API v1 passes. Grain: sensor_id (newest pass that listed it). Parameter code (Wskaźnik - kod), formula and name as published; the closed list of codes is the 71 codes of the 1,875 sensors listed on 13 Nov 2026 (Dev probe 43343164588).
- And these declared checks hold: not_null(sensor_id), unique(sensor_id), not_null(station_id), not_null(parameter_code), accepted_values(parameter_code), not_null(raw_sha256)
- And test `gios_air_quality_sensors_complete` passes: GIOŚ air quality sensors (silver.gios_air_sensors): at least 800 sensors, and each of the five pollutants of the Gold block (PM10, PM2.5, NO2, O3, SO2) on at least 20 stations. A truncated sensor list fails here.

Evidence: warehouse/models/silver/gios_air_quality/gios_air_sensors.sql, warehouse/models/silver/gios_air_quality/_gios_air_quality.yml, ingestion/sources/gios_air_quality.yaml

## SI-76 silver.gios_air_stations `observed`
- Given the newest accepted Bronze data of gios_air_quality
- When Silver is built
- Then `silver.gios_air_stations` holds: GIOŚ air quality monitoring stations (register PL-ENV-010) from the station lists of the daily API v1 passes. Grain: station_id (newest pass that listed it). Names of commune (Gmina), district (Powiat) and voivodeship (Województwo, upper case) as published; the API gives no TERYT codes. Hourly values: silver.gios_air_hourly (entity table). Trial run: see docs/sources/gios_air_quality.md.
- And these declared checks hold: not_null(station_id), unique(station_id), not_null(station_code), not_null(voivodeship), accepted_values(voivodeship), not_null(raw_sha256)
- And test `gios_air_quality_stations_complete` passes: GIOŚ air quality stations (silver.gios_air_stations): the station list covers all 16 voivodeships and at least 250 stations (288 on 12 Nov 2026). A truncated or re-shaped station list fails here.

Evidence: warehouse/models/silver/gios_air_quality/gios_air_stations.sql, warehouse/models/silver/gios_air_quality/_gios_air_quality.yml, ingestion/sources/gios_air_quality.yaml

## SI-77 silver.gios_groundwater_points `observed`
- Given the newest accepted Bronze data of gios_groundwater
- When Silver is built
- Then `silver.gios_groundwater_points` holds: GIOŚ groundwater monitoring points as each year's result files describe them (register PL-ENV-012): point numbers, EU identifiers and groundwater bodies (JCWPd) of the 161, 172 and 174 divisions, PUWG 1992 coordinates, voivodeship, powiat, gmina and locality names as published (no TERYT codes), hydrogeological attributes; an attribute with several values in one year is NULL and named in conflicting_attributes. Dev trial 45816380441: 4,187 point-years, no conflicting attribute. Grain: point_key x survey_year.
- And these declared checks hold: unique, not_null(point_key), not_null(survey_year), not_null(voivodeship), accepted_values(voivodeship), not_null(voivodeship_values), accepted_values(voivodeship_values), not_null(raw_sha256)
- And test `gios_groundwater_points_complete` passes: gios_groundwater: every year has at least 300 monitoring points (Dev probe 45810873298: 348 to 1,374 points a year in the inorganic files), each with both PUWG 1992 coordinates inside Poland's EPSG:2180 extent; a lost file, a shifted column or swapped coordinates fails here.

Evidence: warehouse/models/silver/gios_groundwater/gios_groundwater_points.sql, warehouse/models/silver/gios_groundwater/_gios_groundwater.yml, ingestion/sources/gios_groundwater.yaml

## SI-78 silver.gios_groundwater_results `observed`
- Given the newest accepted Bronze data of gios_groundwater
- When Silver is built
- Then `silver.gios_groundwater_results` holds: GIOŚ groundwater quality monitoring (register PL-ENV-012; licence cc_by_4_0_gios_groundwater, dane.gov.pl dataset 1405): physico-chemical results per monitoring point, indicator and sampling date, 2019 on (diagnostic network 2019 and 2022, operational network 2020, 2021, 2023, 2024). Values as published; below the limit of quantification ('<0,002') the value is NULL with below_limit true and the limit in limit_value, never 0; 'n.o.' (not determined) is not loaded. Dev trial 45816380441: 412,078 rows, 357 indicators, samples 2019-04-02 to 2024-09-25. Grain: point_key x indicator_key x sample_date.
- And these declared checks hold: unique, not_null(point_key), not_null(indicator_key), not_null(sample_date), not_null(survey_year), not_null(indicator_group), accepted_values(indicator_group), not_null(monitoring_kind), accepted_values(monitoring_kind), not_null(value_status), accepted_values(value_status), not_null(raw_sha256)
- And test `gios_groundwater_results_complete` passes: gios_groundwater: every year from the first to the last has results, and an inorganic file with nitrate results; a year holds one monitoring kind (Gold's nitrate measures are per kind; two kinds in one year need a decision); no nitrate limit of quantification above 50 mg/l (a '<' result would then …

Evidence: warehouse/models/silver/gios_groundwater/gios_groundwater_results.sql, warehouse/models/silver/gios_groundwater/_gios_groundwater.yml, ingestion/sources/gios_groundwater.yaml

## SI-79 silver.gios_surface_water_status `observed`
- Given the newest accepted Bronze data of gios_surface_water
- When Silver is built
- Then `silver.gios_surface_water_status` holds: GIOŚ surface-water status assessment 2019-2024 (register PL-ENV-011; licence cc_by_4_0_gios_surface_water): the status class of each surface water body (JCWP) in each of the 19 layers of the PJWP ArcGIS services, water categories rivers, reservoirs, lakes, transitional, coastal; assessments ecological status, ecological potential, chemical status, overall status (monitoring) and overall status with statistical methods; classes, body status and names as published. Dev probe 45924431424: 14,906 rows. Grain: water_category x assessment x kod_jcwp.
- And these declared checks hold: unique, not_null(water_category), accepted_values(water_category), not_null(assessment), accepted_values(assessment), not_null(kod_jcwp), not_null(status_class), accepted_values(status_class), not_null(water_body_status), accepted_values(water_body_status), not_null(fid), not_null(raw_sha256)
- And test `gios_surface_water_status_complete` passes: gios_surface_water: all 19 layers of the five status services have rows (Dev probe 45922872272); within a layer the FIDs are 0 to n-1 without a gap or a repeat, its pages are 1 to k, and every page but the last holds 1,000 features (a lost, stale or cut page fails here).

Evidence: warehouse/models/silver/gios_surface_water/gios_surface_water_status.sql, warehouse/models/silver/gios_surface_water/_gios_surface_water.yml, ingestion/sources/gios_surface_water.yaml

## SI-80 silver.gis_sanitary_food_samples `observed`
- Given the newest accepted Bronze data of gis_sanitary
- When Silver is built
- Then `silver.gis_sanitary_food_samples` holds: GIS annual report (register PLS-018), table "Jakość zdrowotna środków spożywczych": food samples examined by the State Sanitary Inspection laboratories and the per cent disqualified (not meeting health-quality requirements), Poland, all foodstuffs (total) and domestic. Grain: entity (edition) x reference_year x origin_code; every year an edition prints is kept, is_report_year marks the edition's own year. Editions Stan sanitarny kraju 2012-2023 and Raport z działań PIS 2024-2025 (same table and columns); reference years 2010 to 2025. Trial run: see ingestion/sources/gis_sanitary.yaml.
- And these declared checks hold: unique, not_null(entity), not_null(reference_year), not_null(origin_code), accepted_values(origin_code), not_null(edition_family), accepted_values(edition_family), not_null(samples_examined), not_null(disqualified_pct), not_null(raw_sha256)
- And test `gis_sanitary_food_samples_complete` passes: gis_sanitary (register PLS-018): every edition between the first and the last is present, and each one is complete: its years run without gaps up to its report year, every year has a total and a domestic row, each row was pivoted from exactly two cells (samples and per cent), domestic samples do …

Evidence: warehouse/models/silver/gis_sanitary/gis_sanitary_food_samples.sql, warehouse/models/silver/gis_sanitary/_gis_sanitary.yml, ingestion/sources/gis_sanitary.yaml

## SI-81 silver.gleif_legal_entities `observed`
- Given the newest accepted Bronze data of gleif
- When Silver is built
- Then `silver.gleif_legal_entities` holds: GLEIF legal entities: one row per LEI of the newest golden copy, core LEI-CDF attributes typed (names, jurisdiction, legal form, status, addresses, registration); entity = lei2.

Evidence: warehouse/entity/gleif_legal_entities.sql, warehouse/models/bronze/sources.yml, ingestion/sources/gleif.yaml

## SI-82 silver.gleif_relationships `observed`
- Given the newest accepted Bronze data of gleif
- When Silver is built
- Then `silver.gleif_relationships` holds: GLEIF relationship records, child LEI → parent LEI by relationship type, newest golden copy; entity = rr.

Evidence: warehouse/entity/gleif_relationships.sql, warehouse/models/bronze/sources.yml, ingestion/sources/gleif.yaml

## SI-83 silver.gleif_reporting_exceptions `observed`
- Given the newest accepted Bronze data of gleif
- When Silver is built
- Then `silver.gleif_reporting_exceptions` holds: GLEIF reporting exceptions, why an LEI reports no direct or ultimate parent; entity = repex.

Evidence: warehouse/entity/gleif_reporting_exceptions.sql, warehouse/models/bronze/sources.yml, ingestion/sources/gleif.yaml

## SI-84 silver.gpw_ebi_reports `observed`
- Given the newest accepted Bronze data of gpw_ebi
- When Silver is built
- Then `silver.gpw_ebi_reports` holds: EBI issuer reports in GPW's public report list (register CD-007), from bronze.gpw_ebi_reports (newest landed copy of each day of publication), from the first run's floor (1 January 2025) on; held days are kept, so it accumulates. Grain: report_id (GPW geru_id), one row per report. Publication time (Warsaw, as listed), category, report number, issuer name and ISIN, link to the report's page. No titles (persons), no report texts or attachments; KRS, NIP, REGON and LEI are not in the list. Completeness: tests/gpw_ebi_reports_complete.sql. Dev trial 43831909084: 407 reports on 234 days, 2025-01-07 to 2026-11-10.
- And these declared checks hold: not_null(report_id), unique(report_id), not_null(published_at), not_null(category), accepted_values(category), not_null(issuer_name), not_null(link), not_null(raw_sha256)
- And test `gpw_ebi_reports_complete` passes: gpw_ebi: every day held in Bronze is in Silver with all its reports (the newest copy of the day), and every report sits in the day document of its own day of publication. The GPW list states no count per day, so this is the completeness that can be checked: no held day or report lost between Bronze …

Evidence: warehouse/models/silver/gpw_ebi/gpw_ebi_reports.sql, warehouse/models/silver/gpw_ebi/_gpw_ebi.yml, ingestion/sources/gpw_ebi.yaml

## SI-85 silver.gtfs_gdansk_routes `observed`
- Given the newest accepted Bronze data of gtfs_gdansk
- When Silver is built
- Then `silver.gtfs_gdansk_routes` holds: Routes of the ZTM Gdańsk static GTFS timetable (PL-ENV-029), newest landed window of each feed ['gtfs']. Grain: feed × route_id.
- And these declared checks hold: unique, gtfs_feeds_present, not_null(feed), not_null(route_id), not_null(route_type), accepted_values(route_type), not_null(raw_sha256)

Evidence: warehouse/models/silver/gtfs_gdansk/gtfs_gdansk_routes.sql, warehouse/models/silver/gtfs_gdansk/_gtfs_gdansk.yml, ingestion/sources/gtfs_gdansk.yaml

## SI-86 silver.gtfs_gdansk_service_days `observed`
- Given the newest accepted Bronze data of gtfs_gdansk
- When Silver is built
- Then `silver.gtfs_gdansk_service_days` holds: Scheduled service of the ZTM Gdańsk static GTFS timetable (PL-ENV-029) per service day, accumulated over every landed window of each feed ['gtfs']: trips running that day, departures (their stop_times rows) and routes, by GTFS route type. Service days = calendar.txt weekday pattern from start_date to end_date, plus calendar_dates.txt exception_type 1, minus exception_type 2. A day held by several windows takes the newest one downloaded on or before that day (else the earliest) (snapshots_covering counts them). Grain: feed × service_date × route_type.
- And these declared checks hold: unique, gtfs_feeds_present, gtfs_snapshot_choice, gtfs_service_days_contiguous, gtfs_value_between, not_null(feed), not_null(service_date), not_null(route_type), accepted_values(route_type), not_null(snapshot_entity), not_null(snapshot_date), not_null(raw_sha256)

Evidence: warehouse/models/silver/gtfs_gdansk/gtfs_gdansk_service_days.sql, warehouse/models/silver/gtfs_gdansk/_gtfs_gdansk.yml, ingestion/sources/gtfs_gdansk.yaml

## SI-87 silver.gtfs_gdansk_stops `observed`
- Given the newest accepted Bronze data of gtfs_gdansk
- When Silver is built
- Then `silver.gtfs_gdansk_stops` holds: Stops of the ZTM Gdańsk static GTFS timetable (PL-ENV-029), newest landed window of each feed ['gtfs']. Grain: feed × stop_id. Trial counts in the pull request.
- And these declared checks hold: unique, gtfs_feeds_present, not_null(feed), not_null(stop_id), not_null(location_type), accepted_values(location_type), not_null(raw_sha256)

Evidence: warehouse/models/silver/gtfs_gdansk/gtfs_gdansk_stops.sql, warehouse/models/silver/gtfs_gdansk/_gtfs_gdansk.yml, ingestion/sources/gtfs_gdansk.yaml

## SI-88 silver.gtfs_krakow_routes `observed`
- Given the newest accepted Bronze data of gtfs_krakow
- When Silver is built
- Then `silver.gtfs_krakow_routes` holds: Routes of the ZTP Kraków static GTFS timetable (PL-ENV-031), newest landed window of each feed ['GTFS_KRK_A', 'GTFS_KRK_M', 'GTFS_KRK_T']. Grain: feed × route_id.
- And these declared checks hold: unique, gtfs_feeds_present, not_null(feed), not_null(route_id), not_null(route_type), accepted_values(route_type), not_null(raw_sha256)

Evidence: warehouse/models/silver/gtfs_krakow/gtfs_krakow_routes.sql, warehouse/models/silver/gtfs_krakow/_gtfs_krakow.yml, ingestion/sources/gtfs_krakow.yaml

## SI-89 silver.gtfs_krakow_service_days `observed`
- Given the newest accepted Bronze data of gtfs_krakow
- When Silver is built
- Then `silver.gtfs_krakow_service_days` holds: Scheduled service of the ZTP Kraków static GTFS timetable (PL-ENV-031) per service day, accumulated over every landed window of each feed ['GTFS_KRK_A', 'GTFS_KRK_M', 'GTFS_KRK_T']: trips running that day, departures (their stop_times rows) and routes, by GTFS route type. Service days = calendar.txt weekday pattern from start_date to end_date, plus calendar_dates.txt exception_type 1, minus exception_type 2. A day held by several windows takes the newest one downloaded on or before that day (else the earliest) (snapshots_covering counts them). Grain: feed × service_date × route_type.
- And these declared checks hold: unique, gtfs_feeds_present, gtfs_snapshot_choice, gtfs_service_days_contiguous, gtfs_value_between, not_null(feed), not_null(service_date), not_null(route_type), accepted_values(route_type), not_null(snapshot_entity), not_null(snapshot_date), not_null(raw_sha256)

Evidence: warehouse/models/silver/gtfs_krakow/gtfs_krakow_service_days.sql, warehouse/models/silver/gtfs_krakow/_gtfs_krakow.yml, ingestion/sources/gtfs_krakow.yaml

## SI-90 silver.gtfs_krakow_stops `observed`
- Given the newest accepted Bronze data of gtfs_krakow
- When Silver is built
- Then `silver.gtfs_krakow_stops` holds: Stops of the ZTP Kraków static GTFS timetable (PL-ENV-031), newest landed window of each feed ['GTFS_KRK_A', 'GTFS_KRK_M', 'GTFS_KRK_T']. Grain: feed × stop_id. Trial counts in the pull request.
- And these declared checks hold: unique, gtfs_feeds_present, not_null(feed), not_null(stop_id), not_null(location_type), accepted_values(location_type), not_null(raw_sha256)

Evidence: warehouse/models/silver/gtfs_krakow/gtfs_krakow_stops.sql, warehouse/models/silver/gtfs_krakow/_gtfs_krakow.yml, ingestion/sources/gtfs_krakow.yaml

## SI-91 silver.gtfs_poznan_routes `observed`
- Given the newest accepted Bronze data of gtfs_poznan
- When Silver is built
- Then `silver.gtfs_poznan_routes` holds: Routes of the ZTM Poznań static GTFS timetable (PL-ENV-030), newest landed window of each feed ['gtfs']. Grain: feed × route_id.
- And these declared checks hold: unique, gtfs_feeds_present, not_null(feed), not_null(route_id), not_null(route_type), accepted_values(route_type), not_null(raw_sha256)

Evidence: warehouse/models/silver/gtfs_poznan/gtfs_poznan_routes.sql, warehouse/models/silver/gtfs_poznan/_gtfs_poznan.yml, ingestion/sources/gtfs_poznan.yaml

## SI-92 silver.gtfs_poznan_service_days `observed`
- Given the newest accepted Bronze data of gtfs_poznan
- When Silver is built
- Then `silver.gtfs_poznan_service_days` holds: Scheduled service of the ZTM Poznań static GTFS timetable (PL-ENV-030) per service day, accumulated over every landed window of each feed ['gtfs']: trips running that day, departures (their stop_times rows) and routes, by GTFS route type. Service days = calendar.txt weekday pattern from start_date to end_date, plus calendar_dates.txt exception_type 1, minus exception_type 2. A day held by several windows takes the newest one downloaded on or before that day (else the earliest) (snapshots_covering counts them). Grain: feed × service_date × route_type.
- And these declared checks hold: unique, gtfs_feeds_present, gtfs_snapshot_choice, gtfs_service_days_contiguous, gtfs_value_between, not_null(feed), not_null(service_date), not_null(route_type), accepted_values(route_type), not_null(snapshot_entity), not_null(snapshot_date), not_null(raw_sha256)

Evidence: warehouse/models/silver/gtfs_poznan/gtfs_poznan_service_days.sql, warehouse/models/silver/gtfs_poznan/_gtfs_poznan.yml, ingestion/sources/gtfs_poznan.yaml

## SI-93 silver.gtfs_poznan_stops `observed`
- Given the newest accepted Bronze data of gtfs_poznan
- When Silver is built
- Then `silver.gtfs_poznan_stops` holds: Stops of the ZTM Poznań static GTFS timetable (PL-ENV-030), newest landed window of each feed ['gtfs']. Grain: feed × stop_id. Trial counts in the pull request.
- And these declared checks hold: unique, gtfs_feeds_present, not_null(feed), not_null(stop_id), not_null(location_type), accepted_values(location_type), not_null(raw_sha256)

Evidence: warehouse/models/silver/gtfs_poznan/gtfs_poznan_stops.sql, warehouse/models/silver/gtfs_poznan/_gtfs_poznan.yml, ingestion/sources/gtfs_poznan.yaml

## SI-94 silver.gtfs_wroclaw_routes `observed`
- Given the newest accepted Bronze data of gtfs_wroclaw
- When Silver is built
- Then `silver.gtfs_wroclaw_routes` holds: Routes of the Wrocław public transport static GTFS timetable (PL-ENV-032), newest landed window of each feed ['gtfs']. Grain: feed × route_id.
- And these declared checks hold: unique, gtfs_feeds_present, not_null(feed), not_null(route_id), not_null(route_type), accepted_values(route_type), not_null(raw_sha256)

Evidence: warehouse/models/silver/gtfs_wroclaw/gtfs_wroclaw_routes.sql, warehouse/models/silver/gtfs_wroclaw/_gtfs_wroclaw.yml, ingestion/sources/gtfs_wroclaw.yaml

## SI-95 silver.gtfs_wroclaw_service_days `observed`
- Given the newest accepted Bronze data of gtfs_wroclaw
- When Silver is built
- Then `silver.gtfs_wroclaw_service_days` holds: Scheduled service of the Wrocław public transport static GTFS timetable (PL-ENV-032) per service day, accumulated over every landed window of each feed ['gtfs']: trips running that day, departures (their stop_times rows) and routes, by GTFS route type. Service days = calendar.txt weekday pattern from start_date to end_date, plus calendar_dates.txt exception_type 1, minus exception_type 2. A day held by several windows takes the newest one downloaded on or before that day (else the earliest) (snapshots_covering counts them). Grain: feed × service_date × route_type.
- And these declared checks hold: unique, gtfs_feeds_present, gtfs_snapshot_choice, gtfs_service_days_contiguous, gtfs_value_between, not_null(feed), not_null(service_date), not_null(route_type), accepted_values(route_type), not_null(snapshot_entity), not_null(snapshot_date), not_null(raw_sha256)

Evidence: warehouse/models/silver/gtfs_wroclaw/gtfs_wroclaw_service_days.sql, warehouse/models/silver/gtfs_wroclaw/_gtfs_wroclaw.yml, ingestion/sources/gtfs_wroclaw.yaml

## SI-96 silver.gtfs_wroclaw_stops `observed`
- Given the newest accepted Bronze data of gtfs_wroclaw
- When Silver is built
- Then `silver.gtfs_wroclaw_stops` holds: Stops of the Wrocław public transport static GTFS timetable (PL-ENV-032), newest landed window of each feed ['gtfs']. Grain: feed × stop_id. Trial counts in the pull request.
- And these declared checks hold: unique, gtfs_feeds_present, not_null(feed), not_null(stop_id), not_null(location_type), accepted_values(location_type), not_null(raw_sha256)

Evidence: warehouse/models/silver/gtfs_wroclaw/gtfs_wroclaw_stops.sql, warehouse/models/silver/gtfs_wroclaw/_gtfs_wroclaw.yml, ingestion/sources/gtfs_wroclaw.yaml

## SI-97 silver.gugik_egib_counts `observed`
- Given the newest accepted Bronze data of gugik_egib
- When Silver is built
- Then `silver.gugik_egib_counts` holds: GUGiK KI EGiB aggregate WFS (register PL-ENV-006; licence unresolved, internal): register counts of parcels (feature_type dzialki) and buildings (budynki) as the county EGiB services supplied them to the aggregate service on the snapshot date (resultType=hits numberMatched), not a census. Grain: snapshot_date x feature_type x scope x area_code; scope PL (every record of the service), voivodeship and powiat (records whose identifier, ID_DZIALKI or ID_BUDYNKU, starts with the TERYT code; the 380 powiats of TERYT TERC). snapshot_date = the date the round started; complete rounds only (17 parts), all rounds kept. Completeness: tests/gugik_egib_counts_complete.sql. Trial run in docs/sources/gugik_egib.md.
- And these declared checks hold: unique, not_null(snapshot_date), not_null(feature_type), accepted_values(feature_type), not_null(scope), accepted_values(scope), not_null(area_code), not_null(record_count), not_null(raw_sha256)
- And test `gugik_egib_counts_complete` passes: GUGiK KI EGiB (silver.gugik_egib_counts): every snapshot of a feature type holds the national count, the 16 voivodeships and the 380 powiats of the request list (ingestion/to_landing/gugik_egib/). A snapshot with fewer (a request list cut short that still passed the Bronze checks) fails here.

Evidence: warehouse/models/silver/gugik_egib/gugik_egib_counts.sql, warehouse/models/silver/gugik_egib/_gugik_egib.yml, ingestion/sources/gugik_egib.yaml

## SI-98 silver.gugik_nmt_sheets `observed`
- Given the newest accepted Bronze data of gugik_nmt
- When Silver is built
- Then `silver.gugik_nmt_sheets` holds: Every feature of the newest complete version of each service's year as published: gml_id, the 16 properties of DescribeFeatureType as text (godlo, akt_rok, asortyment, format, char_przestrz, blad_sr_wys, uklad_xy, modul_archiwizacji, uklad_h, nr_zglosz, akt_data, czy_ark_wypelniony, url_do_pobrania, zrodlo_danych, dt_pzgik, blad_sr_syt), the footprint (geometry type, srsName, first posList, ring count), provenance (raw_sha256 of the page, source_version, ingested_at), part_index and source_row_number; partitioned by entity (<product>_<datum>_<YYYY>).
- And test `gugik_nmt_sheets_complete` passes: GUGiK elevation sheet indexes (silver.gugik_nmt_sheets, written per service's year by the loader): all six services are present with their years and none is cut short. On 26 Nov 2026 each service listed 8 to 17 years and 81,265 to 447,892 index features (Dev trial 45873287115); a service with fewer …

Evidence: warehouse/entity/gugik_nmt_sheets.sql, warehouse/models/bronze/gugik_nmt.yml, ingestion/sources/gugik_nmt.yaml

## SI-99 silver.gugik_orto_sheets `observed`
- Given the newest accepted Bronze data of gugik_orto
- When Silver is built
- Then `silver.gugik_orto_sheets` holds: Every feature of the newest complete version of each year's feature type as published: gml_id, the 13 properties of DescribeFeatureType as text (godlo, akt_rok, piksel, kolor, zrodlo_danych, uklad_xy, modul_archiwizacji, nr_zglosz, akt_data, czy_ark_wypelniony, url_do_pobrania, dt_pzgik, wlk_pliku_mb), the footprint (geometry type, srsName, first posList, ring count), provenance (raw_sha256 of the page, source_version, ingested_at), part_index and source_row_number; partitioned by entity (orto_<YYYY>).
- And test `gugik_orto_sheets_complete` passes: GUGiK orthophoto sheet index (silver.gugik_orto_sheets, written per year by the loader): every year from 2009 to 2025 is present and none is cut short. On 26 Nov 2026 each of those years held 17,800 to 147,937 index features (resultType=hits, Dev probe 45810994708); a year with fewer than 10,000 (a …

Evidence: warehouse/entity/gugik_orto_sheets.sql, warehouse/models/bronze/gugik_orto.yml, ingestion/sources/gugik_orto.yaml

## SI-100 silver.gunb_rwdz_records `observed`
- Given the newest accepted Bronze data of gunb_rwdz
- When Silver is built
- Then `silver.gunb_rwdz_records` holds: One row per line of the newest copy of each voivodeship file (entity = voivodeship): register number (numer_gunb), office case number, authority, application and decision dates, decision number, voivodeship, TERYT code, kind of investment, object category and cubature as published text, plus provenance. A record is repeated on one line per plot (the plot columns are not read).

Evidence: warehouse/entity/gunb_rwdz_records.sql, warehouse/models/bronze/gunb_rwdz.yml, ingestion/sources/gunb_rwdz.yaml

## SI-101 silver.gus_culture_participation_tables `observed`
- Given the newest accepted Bronze data of gus_culture_participation
- When Silver is built
- Then `silver.gus_culture_participation_tables` holds: GUS Uczestnictwo ludności w kulturze (register PLS-028): survey estimates in % of persons aged 15 or more (visiting museums in Poland, using a library, attending theatre), Poland, total and by sex, reference year = survey edition. Grain: table_code x measure_code x area_name x group_code x period_year. Tables found by title and column header (warehouse/macros/gus_tables.sql); value as published, cell_status from the GUS symbols (rows without a value are kept with their status). History and trial run: see ingestion/sources/gus_culture_participation.yaml.
- And these declared checks hold: unique, not_null(table_code), not_null(measure_code), not_null(unit_code), not_null(area_name), not_null(group_code), not_null(period_year), not_null(cell_status), accepted_values(cell_status), not_null(raw_sha256)
- And test `gus_culture_participation_tables_complete` passes: gus_culture_participation (warehouse/macros/gus_tables.sql): every period x measure of the Silver model has all three sex groups (survey editions). A table whose title or header stops matching in a new edition, or a layout that loses the voivodeship rows, fails here instead of thinning the series …

Evidence: warehouse/models/silver/gus_culture_participation/gus_culture_participation_tables.sql, warehouse/models/silver/gus_culture_participation/_gus_culture_participation.yml, ingestion/sources/gus_culture_participation.yaml

## SI-102 silver.gus_culture_tables `observed`
- Given the newest accepted Bronze data of gus_culture
- When Silver is built
- Then `silver.gus_culture_tables` holds: GUS Kultura i dziedzictwo narodowe (register PLS-027): curated tables of each edition (museum visitors, cinema admissions, cinemas, public library users, public libraries), Poland and the 16 voivodeships, reference year = edition year. Grain: table_code x measure_code x area_name x group_code x period_year. Tables found by title and column header (warehouse/macros/gus_tables.sql); value as published, cell_status from the GUS symbols (rows without a value are kept with their status). History and trial run: see ingestion/sources/gus_culture.yaml.
- And these declared checks hold: unique, not_null(table_code), not_null(measure_code), not_null(unit_code), not_null(area_name), not_null(group_code), not_null(period_year), not_null(cell_status), accepted_values(cell_status), not_null(raw_sha256)
- And test `gus_culture_tables_complete` passes: gus_culture (warehouse/macros/gus_tables.sql): every period x measure of the Silver model has all 17 areas (Poland and the 16 voivodeships); every year between the first and the last edition is present.

Evidence: warehouse/models/silver/gus_culture/gus_culture_tables.sql, warehouse/models/silver/gus_culture/_gus_culture.yml, ingestion/sources/gus_culture.yaml

## SI-103 silver.gus_exam_results_eighth_grade `observed`
- Given the newest accepted Bronze data of gus_exam_results
- When Silver is built
- Then `silver.gus_exam_results_eighth_grade` holds: GUS republication of the CKE/OKE results (register PLS-025, #449): mean eighth-grade exam result in % of the maximum number of points, Poland ('Ogółem') and the 16 voivodeships (names as printed), 8 subjects (Polish, mathematics, English, German, French, Spanish, Russian, Italian), sex (ogółem, dziewczęta, chłopcy), annual 2019-2025, from the newest copy of the GUS CSV. Grain: area_name x subject x sex x period_year. value as published (whole per cent); a row with a GUS sign keeps value null and the sign in flag ('(.)' missing, '(–)' nil), never 0. History and trial run: see ingestion/sources/gus_exam_results.yaml and the PR.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(variable_name), accepted_values(variable_name), not_null(country_name), accepted_values(country_name), not_null(area_name), accepted_values(area_name), not_null(subject), not_null(subject_code), accepted_values(subject_code), not_null(sex), not_null(sex_code) and 7 more
- And test `gus_exam_results_eighth_grade_complete` passes: gus_exam_results: the CSV is a full grid. Every year from 2019 to the newest one has every area x subject x sex (17 areas x 8 subjects x 3 sex groups = 408 rows), and Poland ('Ogółem', sex ogółem) has a value for Polish and mathematics, the subjects every pupil sits.

Evidence: warehouse/models/silver/gus_exam_results/gus_exam_results_eighth_grade.sql, warehouse/models/silver/gus_exam_results/_gus_exam_results.yml, ingestion/sources/gus_exam_results.yaml

## SI-104 silver.gus_health_tables `observed`
- Given the newest accepted Bronze data of gus_health
- When Silver is built
- Then `silver.gus_health_tables` holds: GUS Zdrowie i ochrona zdrowia (register PLS-004, health family; #2451): curated tables of each edition 2012- (doctors and nurses on 31 December, from "Pracownicy medyczni według województw"; general hospitals, their beds, beds per 10,000 population and inpatients in the year, from "Szpitale ogólne według województw"), Poland and the 16 voivodeships, reference year = edition year. Grain: table_code x measure_code x area_name x group_code x period_year. Doctors and nurses of reference years to 2020 are doctors_pre2021 and nurses_pre2021 (GUS: the 2021 edition's data are not comparable with earlier editions). Tables found by title and column header (warehouse/macros/gus_tables.sql); value as published, cell_status from the GUS symbols ('-' is nil without a value; rows without a value are kept with their status); table_title and table_notes keep the sheet's title and footnotes as printed.
- And these declared checks hold: unique, not_null(table_code), accepted_values(table_code), not_null(measure_code), accepted_values(measure_code), not_null(unit_code), accepted_values(unit_code), not_null(area_name), accepted_values(area_name), not_null(group_code), not_null(period_year), not_null(cell_status), accepted_values(cell_status), not_null(raw_sha256)
- And test `gus_health_tables_complete` passes: gus_health (warehouse/macros/gus_tables.sql): every period x measure of the Silver model has all 17 areas (Poland and the 16 voivodeships), and every measure has every year from its first to its last edition; the six measures together cover every year from the first edition of the tables (2012) to …

Evidence: warehouse/models/silver/gus_health/gus_health_tables.sql, warehouse/models/silver/gus_health/_gus_health.yml, ingestion/sources/gus_health.yaml

## SI-105 silver.gus_nsp2021_tables `observed`
- Given the newest accepted Bronze data of gus_nsp2021
- When Silver is built
- Then `silver.gus_nsp2021_tables` holds: GUS NSP 2021 census (register PLS-005): curated final-results tables (population 2011 and 2021, urban and rural population, urban share, census activity, employment and unemployment rates), Poland and the 16 voivodeships. Grain: table_code x measure_code x area_name x group_code x period_year. Tables found by title and column header (warehouse/macros/gus_tables.sql); value as published, cell_status from the GUS symbols (rows without a value are kept with their status). Trial run: see ingestion/sources/gus_nsp2021.yaml.
- And these declared checks hold: unique, not_null(table_code), not_null(measure_code), not_null(unit_code), not_null(area_name), not_null(group_code), not_null(period_year), not_null(cell_status), accepted_values(cell_status), not_null(raw_sha256)
- And test `gus_nsp2021_tables_complete` passes: GUS NSP 2021 census tables (warehouse/macros/gus_tables.sql): the one-off workbooks must give exactly the curated measure x period combinations (26, 442 rows: 8 population and labour, 18 housing), each with all 17 areas (Poland and the 16 voivodeships).

Evidence: warehouse/models/silver/gus_nsp2021/gus_nsp2021_tables.sql, warehouse/models/silver/gus_nsp2021/_gus_nsp2021.yml, ingestion/sources/gus_nsp2021.yaml

## SI-106 silver.gus_psr2020_matrix `observed`
- Given the newest accepted Bronze data of gus_psr2020
- When Silver is built
- Then `silver.gus_psr2020_matrix` holds: GUS PSR 2020 agricultural census (register PLS-006), the national tables (Poland; #2922): part 1 of "Charakterystyka gospodarstw rolnych w 2020 r.", the characteristics matrices TABL. 3 to 9, 11 and 12 (census 2020, warehouse/macros/gus_matrix.sql) and TABL. 2 (2010 and 2020) and 10 (2020), and the national tables of the "Raport z wyników" annex (aneks_01, 02, 09, 10, 14, 15, 19, 20, 25, 28, 29, 33; 2010 and 2020), read by explicit row lists (warehouse/macros/gus_grid.sql).
- And these declared checks hold: unique, unique, not_null(table_code), not_null(scope_code), accepted_values(scope_code), not_null(unit_code), accepted_values(unit_code), not_null(item_path), not_null(group_code), not_null(period_year), not_null(cell_status), accepted_values(cell_status), not_null(ambiguous), not_null(raw_sha256)
- And test `gus_psr2020_matrix_complete` passes: GUS PSR 2020 national tables: the part 1 characteristics matrices (warehouse/macros/gus_matrix.sql), part 1 TABL. 2 and 10 and the national tables of the "Raport z wyników" annex (explicit row lists, warehouse/macros/gus_grid.sql).

Evidence: warehouse/models/silver/gus_psr2020/gus_psr2020_matrix.sql, warehouse/models/silver/gus_psr2020/_gus_psr2020.yml, ingestion/sources/gus_psr2020.yaml

## SI-107 silver.gus_psr2020_tables `observed`
- Given the newest accepted Bronze data of gus_psr2020
- When Silver is built
- Then `silver.gus_psr2020_tables` holds: GUS PSR 2020 agricultural census (register PLS-006): curated tables of part 2 of "Charakterystyka gospodarstw rolnych w 2020 r." (holdings 2010 and 2020, agricultural land, average agricultural land per holding, cattle, pigs; Poland and the 16 voivodeships), of part 1 (TABL. 1, Poland by area group of agricultural land, 2010 and 2020) and of the "Raport z wyników" annex (its eleven voivodeship tables of counts, areas and densities, 2010 and 2020; #2922). Grain: table_code x measure_code x area_name x group_code x period_year; group_code is the breakdown printed across the columns or rows ('_T' the table's total). Tables found by title, column header and (annex) sheet name, the period of the annex and part 1 tables by the year row above the areas (warehouse/macros/gus_tables.sql); value as published, cell_status from the GUS symbols (rows without a value are kept with their status).
- And these declared checks hold: unique, not_null(table_code), not_null(measure_code), not_null(unit_code), not_null(area_name), not_null(group_code), not_null(period_year), not_null(cell_status), accepted_values(cell_status), not_null(raw_sha256)
- And test `gus_psr2020_tables_complete` passes: GUS PSR 2020 census tables (warehouse/macros/gus_tables.sql): the one-off workbooks must give exactly the curated table x measure x period combinations, each with all its groups (the breakdown printed across the columns or rows, group_code) and every group with all its areas (17: Poland and the 16 …

Evidence: warehouse/models/silver/gus_psr2020/gus_psr2020_tables.sql, warehouse/models/silver/gus_psr2020/_gus_psr2020.yml, ingestion/sources/gus_psr2020.yaml

## SI-108 silver.gus_strateg_indicators `observed`
- Given the newest accepted Bronze data of gus_strateg
- When Silver is built
- Then `silver.gus_strateg_indicators` holds: GUS STRATEG API (register PLS-003; licence cc_by_4_0_gus_strateg, the licence of the STRATEG API spec): the indicators of the Strategy for Responsible Development (SOR, strategy 78), names and unit as published in Polish and English, the SOR objective, the territorial levels and years offered, and the strategy's base, intermediate and target values as published JSON text (targets are not observations). Grain: indicator_id x dimension_id.
- And these declared checks hold: unique, not_null(indicator_id), not_null(dimension_id), not_null(indicator_name_pl), not_null(unit_code), not_null(raw_sha256)
- And test `gus_strateg_indicators_complete` passes: gus_strateg: the SOR list held 83 indicator dimensions (Dev probe 45746504682, 26 Nov 2026). A list cut short (fewer than 80) or an indicator without the levels and years STRATEG gives for it fails here instead of thinning Gold silently. One test per Silver model (it reads only this model).

Evidence: warehouse/models/silver/gus_strateg/gus_strateg_indicators.sql, warehouse/models/silver/gus_strateg/_gus_strateg.yml, ingestion/sources/gus_strateg.yaml

## SI-109 silver.gus_strateg_observations `observed`
- Given the newest accepted Bronze data of gus_strateg
- When Silver is built
- Then `silver.gus_strateg_observations` holds: Observed values of the SOR indicators in GUS STRATEG (register PLS-003): level 0 (EU aggregates and EU countries, Poland 100000000000) and level 2 (voivodeships), by year; value as published (published text in value_text; text that is not a number keeps value null, value_status not_numeric, never 0; a year whose 16 voivodeship values are all 0 is a year without data that STRATEG filled with zeros: value null, value_status zero_filled); unit of the SOR list. Overlaps GUS BDL and Eurostat by design (source kept, never deduplicated). Grain: indicator_id x dimension_id x level_id x territory_code x period_year.
- And these declared checks hold: unique, not_null(indicator_id), not_null(dimension_id), not_null(level_id), accepted_values(level_id), not_null(territory_code), not_null(period_year), not_null(value_status), accepted_values(value_status), not_null(unit_code), not_null(raw_sha256)
- And test `gus_strateg_observations_complete` passes: gus_strateg: every SOR indicator dimension with observed values has a value for Poland (level 0, territory 100000000000); every level-2 value is a voivodeship code (10 + an even TERC code 02-32 + 00000000) or Poland; and a year that has voivodeship values has all 16 (Dev trial 45757803813: 21 …

Evidence: warehouse/models/silver/gus_strateg/gus_strateg_observations.sql, warehouse/models/silver/gus_strateg/_gus_strateg.yml, ingestion/sources/gus_strateg.yaml

## SI-110 silver.gus_tourism_tables `observed`
- Given the newest accepted Bronze data of gus_tourism
- When Silver is built
- Then `silver.gus_tourism_tables` holds: GUS Turystyka (register PLS-035): curated tables of each edition (tourist accommodation establishments and bed places on 31 July, tourists accommodated, overnight stays), Poland and the 16 voivodeships, reference year = edition year. Grain: table_code x measure_code x area_name x group_code x period_year. Tables found by title and column header (warehouse/macros/gus_tables.sql); value as published, cell_status from the GUS symbols (rows without a value are kept with their status). History and trial run: see ingestion/sources/gus_tourism.yaml.
- And these declared checks hold: unique, not_null(table_code), not_null(measure_code), not_null(unit_code), not_null(area_name), not_null(group_code), not_null(period_year), not_null(cell_status), accepted_values(cell_status), not_null(raw_sha256)
- And test `gus_tourism_tables_complete` passes: gus_tourism (warehouse/macros/gus_tables.sql): every period x measure of the Silver model has all 17 areas (Poland and the 16 voivodeships); every year between the first and the last edition is present.

Evidence: warehouse/models/silver/gus_tourism/gus_tourism_tables.sql, warehouse/models/silver/gus_tourism/_gus_tourism.yml, ingestion/sources/gus_tourism.yaml

## SI-111 silver.icp_observations `observed`
- Given the newest accepted Bronze data of world_bank_icp
- When Silver is built
- Then `silver.icp_observations` holds: International Comparison Program 2021 (source 90) of the newest page of every series: one row per economy or region × classification (measure) × series (expenditure category) × year with a value; value as double plus the source lexeme.
- And these declared checks hold: unique, not_null(economy_code), not_null(classification_code), not_null(series_code), not_null(year), not_null(value), not_null(raw_sha256)

Evidence: warehouse/models/silver/world_bank_icp/icp_observations.sql, warehouse/models/silver/world_bank_icp/_world_bank_icp.yml, ingestion/sources/world_bank_icp.yaml

## SI-112 silver.ids_observations `observed`
- Given the newest accepted Bronze data of world_bank_ids
- When Silver is built
- Then `silver.ids_observations` holds: International Debt Statistics of the newest bulk archive, one row per debtor economy × counterpart area × series × year; value as double plus the source lexeme. Debtors are about 120 low- and middle-income economies and their groups (no Poland, no EU member state); counterpart WLD (world).
- And these declared checks hold: unique, not_null(economy_code), not_null(counterpart_code), not_null(series_code), relationships(series_code), not_null(year), not_null(raw_sha256)

Evidence: warehouse/models/silver/world_bank_ids/ids_observations.sql, warehouse/models/silver/world_bank_ids/_world_bank_ids.yml, ingestion/sources/world_bank_ids.yaml

## SI-113 silver.ids_series `observed`
- Given the newest accepted Bronze data of world_bank_ids
- When Silver is built
- Then `silver.ids_series` holds: IDS series with name, definitions, topic, source, aggregation method and licence from the series member, plus every series the observations use that the series member lacks (in_series_metadata false, name from the observations; one in the 7 Nov 2026 archive: DT.TDS.DECT.GN.ZS). One row per series (series_code).
- And these declared checks hold: not_null(series_code), unique(series_code), not_null(in_series_metadata)
- And test `ids_series_not_empty` passes: World Bank IDS (#2756): silver.ids_series holds series described by the archive's series member. The member is found by name (IDS_SeriesMetaData.csv); a renamed member would leave only the series taken from the observations (in_series_metadata false). Returns one row when no described series exists.
- And test `ids_series_observed_only` passes: World Bank IDS (#2813): ids_series takes every series code the observations use (#2799), so the relationships test from ids_observations to it cannot fail any more. This catches what it used to: a series-code normalisation bug.

Evidence: warehouse/models/silver/world_bank_ids/ids_series.sql, warehouse/models/silver/world_bank_ids/_world_bank_ids.yml, ingestion/sources/world_bank_ids.yaml

## SI-114 silver.ilostat_observations `observed`
- Given the newest accepted Bronze data of ilostat
- When Silver is built
- Then `silver.ilostat_observations` holds: ILOSTAT labour statistics from bronze.ilostat_observations (bulk indicator files, CC BY 4.0): newest version of each indicator file (entity) — une_deap_sex_age_rt_a / _q (unemployment rate by sex and age), emp_dwap_sex_age_rt_a (employment-to-population ratio), eap_dwap_sex_age_rt_a (labour force participation rate), eip_neet_sex_rt_a (youth NEET rate); national (reported) series of every country and ILO region the ILO publishes. Grain: entity × series_key × time_period (series_key = ref_area, source, indicator, sex, classif1). Values in per cent.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(indicator), not_null(freq), accepted_values(freq), not_null(ref_area), not_null(sex), accepted_values(sex), not_null(time_period), not_null(raw_sha256)

Evidence: warehouse/models/silver/ilostat/ilostat_observations.sql, warehouse/models/silver/ilostat/_ilostat.yml, ingestion/sources/ilostat.yaml

## SI-115 silver.imgw_api_stations `observed`
- Given the newest accepted Bronze data of imgw_api
- When Silver is built
- Then `silver.imgw_api_stations` holds: IMGW automatic stations as listed by /api/data/meteo/ (newest landed snapshot): IMGW 9-digit station code, name, longitude and latitude, altitude, founding year. Grain: station_code. No voivodeship or TERYT code (the endpoint gives none).
- And these declared checks hold: unique, not_null(station_code), not_null(station_name), not_null(raw_sha256)
- And test `imgw_api_stations_complete` passes: IMGW API station list (silver.imgw_api_stations): at least 500 stations with coordinates (788 on 13 Nov 2026, Dev probe 43336937240). Fewer means the meteo snapshot was partial.

Evidence: warehouse/models/silver/imgw_api/imgw_api_stations.sql, warehouse/models/silver/imgw_api/_imgw_api.yml, ingestion/sources/imgw_api.yaml

## SI-116 silver.imgw_api_synop `observed`
- Given the newest accepted Bronze data of imgw_api
- When Silver is built
- Then `silver.imgw_api_synop` holds: IMGW-PIB public data API, synoptic stations (register PL-ENV-008): provisional current observations from every landed snapshot of /api/data/synop, the newest snapshot of each station and observation hour. Grain: station_id (WMO index as the API gives it) x observed_at (UTC hour). Temperature °C, wind speed m/s, wind direction degrees, relative humidity %, precipitation mm, pressure hPa, as published; null when the API sends null. History grows with the snapshots (from the first scheduled run); trial run in ingestion/sources/imgw_api.yaml.
- And these declared checks hold: unique, not_null(station_id), not_null(station_name), not_null(observed_at), not_null(raw_sha256)
- And test `imgw_api_synop_complete` passes: IMGW API synop snapshots (silver.imgw_api_synop): every observation hour held has at least 40 of the 62 synoptic stations the API lists (Dev probe 43336937240). Fewer means a snapshot was cut or the API served a partial list; a warning, because the API's own outages must not stop the pipeline.

Evidence: warehouse/models/silver/imgw_api/imgw_api_synop.sql, warehouse/models/silver/imgw_api/_imgw_api.yml, ingestion/sources/imgw_api.yaml

## SI-117 silver.imgw_archive_synop_daily `observed`
- Given the newest accepted Bronze data of imgw_archive
- When Silver is built
- Then `silver.imgw_archive_synop_daily` holds: The s_d member of each newest ZIP as published: one row per station and day, the 65 fields of s_d_nagłówek.csv as text (lower-case names: nsp station code, post name, rok, mc, dz, then value/status pairs such as std/wstd), provenance (raw_sha256, source_version, ingested_at) and source_row_number; partitioned by entity (the ZIP).
- And test `imgw_archive_synop_daily_complete` passes: IMGW daily synop archive (silver.imgw_archive_synop_daily, written per ZIP by the loader): every station-day of the s_d files carries all seven parameters (TMAX, TMIN, STD, TMNG, SMDB, PKSN, USL), measured or with its status; a day with fewer means a field pair was lost in Silver.

Evidence: warehouse/entity/imgw_archive_synop_daily.sql, warehouse/models/bronze/imgw_archive.yml, ingestion/sources/imgw_archive.yaml

## SI-118 silver.imgw_archive_synop_stations `observed`
- Given the newest accepted Bronze data of imgw_archive
- When Silver is built
- Then `silver.imgw_archive_synop_stations` holds: Station dimension of the IMGW daily synoptic archive (register PL-ENV-009): one row per station_code (IMGW 9-digit code) found in silver.imgw_archive_synop_daily, with the name on its newest observation day, first and last day, days held, coordinates and altitude where the IMGW API station list (/api/data/meteo/) has the same code, and api_synop_station_id, the id_stacji of /api/data/synop ('12' + the last three digits of a synoptic code, the station number of the archive's wykaz_stacji.csv). No TERYT code (IMGW gives none). Grain: station_code. Trial run in ingestion/sources/imgw_archive.yaml.
- And these declared checks hold: unique, not_null(station_code), not_null(station_name), not_null(first_date), not_null(in_api_station_list), not_null(raw_sha256)
- And test `imgw_archive_synop_stations_complete` passes: IMGW synoptic station dimension: the newest month of the archive has at least 50 stations (59 in October 2026; 57 to 63 a year since 1966, Dev probe 43336937240). Fewer means a month's files were not loaded whole.

Evidence: warehouse/models/silver/imgw_archive/imgw_archive_synop_stations.sql, warehouse/models/silver/imgw_archive/_imgw_archive.yml, ingestion/sources/imgw_archive.yaml

## SI-119 silver.internet_gov_broadband_coverage `observed`
- Given the newest accepted Bronze data of internet_gov_broadband
- When Silver is built
- Then `silver.internet_gov_broadband_coverage` holds: internet.gov.pl broadband, "Polska w zasięgu stacjonarnego dostępu do internetu" (register PL-ENV-034): fixed broadband coverage of address points from the national report of each quarter. Grain: reference_date x table_code x area_code x class_code. territory: the 16 voivodeships (TERC code from the printed name) and Poland, class '_T' (coverages, address points in coverage, all address points); bandwidth: Poland by bandwidth class in Mb/s and '_T' (coverages and address points in coverage, each with its printed share); service_type: Poland by kind of coverage and '_T' (address points, printed share of all address points). Values as printed (counts; shares in per cent, with address_points_share_basis naming what they are shares of). History (reference dates 30 June 2024 to 30 September 2026) and trial run: see ingestion/sources/internet_gov_broadband.yaml.
- And these declared checks hold: unique, not_null(reference_date), not_null(period_label), not_null(table_code), accepted_values(table_code), not_null(area_code), accepted_values(area_code), not_null(class_code), accepted_values(class_code), accepted_values(address_points_share_basis), not_null(address_points), not_null(raw_sha256)
- And test `internet_gov_broadband_coverage_complete` passes: internet_gov_broadband (register PL-ENV-034): every quarter between the first and the last edition is present and complete. Per reference date: the territory table holds exactly the 16 voivodeships of poc_internet_gov_broadband_voivodeships() (every printed name mapped to a TERC code, nothing else) …
- And test `internet_gov_broadband_editions_in_silver` passes: internet_gov_broadband (register PL-ENV-034): every table of every edition in the newest Bronze copy yields Silver rows, so no landed edition or table is lost between the layers (a label or reference date the Silver model no longer reads would otherwise drop it silently).

Evidence: warehouse/models/silver/internet_gov_broadband/internet_gov_broadband_coverage.sql, warehouse/models/silver/internet_gov_broadband/_internet_gov_broadband.yml, ingestion/sources/internet_gov_broadband.yaml

## SI-120 silver.irena_stat_electricity `observed`
- Given the newest accepted Bronze data of irena_stat
- When Silver is built
- Then `silver.irena_stat_electricity` holds: IRENASTAT electricity statistics (register GL-035; licence unresolved, internal): installed electrical capacity in MW (stock, end of year) and electricity generation in GWh (flow, the year) by country or area (ISO3 as published), technology (26 published technologies, parents and children side by side, never summed) and grid connection (All, On-grid, Off-grid), annual, as published in the newest release of table Country_ELECSTAT. A cell without a value keeps value null with its status, never 0. Grain: country_code x technology x data_type x grid_connection x year.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(country_code), not_null(technology), accepted_values(technology), not_null(data_type), accepted_values(data_type), not_null(measure), accepted_values(measure), not_null(unit_code), accepted_values(unit_code), not_null(grid_connection), accepted_values(grid_connection) and 3 more
- And test `irena_stat_electricity_complete` passes: irena_stat: the newest release holds both measures for at least 200 countries or areas (224 in release 2026 H2, Dev probe 45866615504), Poland (POL) with Total Renewable capacity and generation of every grid total ('All') from 2000 to the release's last year, a last year no older than two years …
- And test `irena_stat_entities_in_silver` passes: irena_stat: every entity in Bronze yields Silver rows. A table whose layout the Silver model no longer reads would otherwise drop out silently; returns the entity without Silver rows.

Evidence: warehouse/models/silver/irena_stat/irena_stat_electricity.sql, warehouse/models/silver/irena_stat/_irena_stat.yml, ingestion/sources/irena_stat.yaml

## SI-121 silver.itu_datahub_observations `observed`
- Given the newest accepted Bronze data of itu_datahub
- When Silver is built
- Then `silver.itu_datahub_observations` holds: ITU DataHub ICT indicators (register GL-031; licence unresolved, internal) as the World Bank republishes them in Data360 dataset ITU_DH (file ITU_DH.csv): subscriptions, internet use, households with access, coverage, bandwidth, traffic, prices and ICT skills by economy (ISO3 as published) and year, annual, with the indicator-specific breakdowns sex, age, urbanisation and skill level as published ('_T' total, '_Z' not applicable) and the unit as published (one indicator can be published in several units). Text values of the IT_COMP_* indicators stay in value_text with value null, never 0. Grain: indicator x ref_area x sex x age x urbanisation x comp_breakdown_1 x comp_breakdown_2 x comp_breakdown_3 x unit_measure x time_period. Dev trial 45874151208: 144,549 rows, 39 indicators, 236 economies, 2000-2025.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(database_id), accepted_values(database_id), not_null(indicator), not_null(ref_area), not_null(sex), accepted_values(sex), not_null(age), accepted_values(age), not_null(urbanisation), accepted_values(urbanisation), not_null(comp_breakdown_1) and 16 more
- And test `itu_datahub_entities_in_silver` passes: itu_datahub: every entity in Bronze yields Silver rows. A file whose layout the Silver model no longer reads would otherwise drop out silently; returns the entity without Silver rows.
- And test `itu_datahub_observations_complete` passes: itu_datahub: the newest ITU_DH file holds at least 39 indicators (40 named by the Data360 indicator list, Dev probe 45871438953), the internet-use total (IT_NET_USER, PT_POP, sex, age and urbanisation '_T') for at least 200 economies, Poland's series of it from 2000 without a gap to a year no older …

Evidence: warehouse/models/silver/itu_datahub/itu_datahub_observations.sql, warehouse/models/silver/itu_datahub/_itu_datahub.yml, ingestion/sources/itu_datahub.yaml

## SI-122 silver.kgpsp_interventions_counts `observed`
- Given the newest accepted Bronze data of kgpsp_interventions
- When Silver is built
- Then `silver.kgpsp_interventions_counts` holds: KG PSP standard summary tables (register EX-003), tables 1 (incidents by type and size) and 10 (deaths and injured in fires and local hazards, counts only), per year from 2016. Grain: report_year x table_code x area_code x area_name x measure_code. 2016-2022: Poland (PL) and the 16 voivodeships as published; 2023 on: one row per gmina (TERYT WWPPGG), the only level published; the 2024 tables print three codes twice for two different gminas (060303 Chełm and Sawin, 100102 Bełchatów and Kleszczów, 200209 Supraśl and Grabówka), so the name is part of the grain (the voivodeship, the code's first two digits, is right for both). Columns found by header text (kgpsp_interventions_counts.sql); values as published, a non-number is value_status not_numeric without a value. Trial run: see ingestion/sources/kgpsp_interventions.yaml.
- And these declared checks hold: unique, not_null(report_year), not_null(table_code), accepted_values(table_code), not_null(layout), accepted_values(layout), not_null(area_level), accepted_values(area_level), not_null(area_code), not_null(area_name), accepted_values(voivodeship_code), not_null(measure_code), accepted_values(measure_code), not_null(value_status) and 2 more
- And test `kgpsp_interventions_city_districts` passes: kgpsp_interventions: a year whose gmina tables lack a TERYT code of a city with districts (the city row and every district: Wrocław 0264 6 codes, Łódź 1061 6, Kraków 1261 5, Warszawa 1465 19, Poznań 3064 6).
- And test `kgpsp_interventions_counts_complete` passes: KG PSP standard tables (models/silver/kgpsp_interventions/kgpsp_interventions_counts.sql): a header the model no longer reads, a year left out or a column put under the wrong code fails here. Rows returned = problems: (1) every year from 2016 to the newest has both tables; (2) every area (code and …
- And test `kgpsp_interventions_entities_in_silver` passes: kgpsp_interventions: every year in Bronze (entity tabele_<year>) yields Silver rows of both tables. A workbook whose header texts the Silver model no longer finds would otherwise leave its year out silently; returns the entity and the member without Silver rows.

Evidence: warehouse/models/silver/kgpsp_interventions/kgpsp_interventions_counts.sql, warehouse/models/silver/kgpsp_interventions/_kgpsp_interventions.yml, ingestion/sources/kgpsp_interventions.yaml

## SI-123 silver.knf_banking_series `observed`
- Given the newest accepted Bronze data of knf_banking
- When Silver is built
- Then `silver.knf_banking_series` holds: KNF monthly banking-sector data (register PLG-017): every value of the current workbook "Dane miesięczne sektora bankowego" (entity banking_monthly, newest Landing copy), January 2018 to the newest month (September 2026 in the workbook of 13 November 2026; capital adequacy and overdue receivables quarterly). Grain: entity x sheet_name x group_label x item_path x period_end. Blocks found by their date header rows and the bank group above them; items identified by their headings and labels (item_path), never by row position; values as stored (zł, counts, fractions under '%' formats); empty cells absent, never 0. Layout and trial run: see the model header and ingestion/sources/knf_banking.yaml.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(sheet_name), accepted_values(sheet_name), not_null(group_label), accepted_values(group_label), not_null(item_path), not_null(frequency), accepted_values(frequency), not_null(period_end), not_null(cell_status), accepted_values(cell_status), not_null(raw_sha256)
- And test `knf_banking_entities_in_silver` passes: knf_banking: every workbook in Bronze yields Silver rows. A workbook whose date header rows the Silver model no longer finds would otherwise leave the source empty silently; returns the entity without Silver rows.
- And test `knf_banking_series_complete` passes: knf_banking: every block (sheet x bank group) has a value for every period between its first and last period (months, or quarter ends for the quarterly blocks), and the four bank groups of the balance sheet are there.

Evidence: warehouse/models/silver/knf_banking/knf_banking_series.sql, warehouse/models/silver/knf_banking/_knf_banking.yml, ingestion/sources/knf_banking.yaml

## SI-124 silver.knf_entities_esma_entries `observed`
- Given the newest accepted Bronze data of knf_entities
- When Silver is built
- Then `silver.knf_entities_esma_entries` holds: KNF supervised entities, route 1 (register PLG-016, #2994): one row per entry of the ESMA registers core esma_registers_upreg whose home member state is Poland, from the newest landed answer. Grain: entry_id (ESMA id). Entity type, office type (head office or branch), status, authorisation or notification date, withdrawal date, LEI where filled (71 of 623 entries; branches may carry the firm's LEI), competent authority, host member states of branches; no addresses. History: authorisations from 1991 (623 entries, 478 Active and 145 Inactive, on 26 Nov 2026; Dev trial in ingestion/sources/knf_entities.yaml). ESMA legal notice of the registers site: reproduction authorised with the source acknowledged (open-conditional).
- And these declared checks hold: not_null(entry_id), unique(entry_id), not_null(esma_db_id), unique(esma_db_id), not_null(entity_name), not_null(entity_type_code), accepted_values(entity_type_code), not_null(office_type), accepted_values(office_type), not_null(status), accepted_values(status), not_null(home_member_state), accepted_values(home_member_state), not_null(authorised_on) and 2 more
- And test `knf_entities_esma_entries_complete` passes: knf_entities (PLG-016): every document of the newest ESMA register answer is in Silver (source_row_number 1..n without a gap, so a dropped row fails here) and the slice is not empty. One test per Silver model (it reads no other model).

Evidence: warehouse/models/silver/knf_entities/knf_entities_esma_entries.sql, warehouse/models/silver/knf_entities/_knf_entities.yml, ingestion/sources/knf_entities.yaml

## SI-125 silver.knf_espi_reports `observed`
- Given the newest accepted Bronze data of knf_espi
- When Silver is built
- Then `silver.knf_espi_reports` holds: ESPI issuer reports in KNF's public OAM list (register CD-006), from bronze.knf_espi_reports (newest landed copy of each day of receipt), from the first run's floor (1 January 2025) on; held days are kept, so it accumulates. Grain: report_id (OAM document id), one row per report. Issuer name, day received, ESPI form code of the title (report_type), link to the report's page, the day's stated report count. No titles (persons), no report texts or attachments, no issuer identifiers (the list gives none). Completeness: tests/knf_espi_reports_complete.sql. Dev trial 43831909084: 2,190 reports, 525 issuers, 30 days of receipt 2026-09-30 to 2026-10-31 (the trial's window).
- And these declared checks hold: not_null(report_id), unique(report_id), not_null(issuer_name), not_null(received_date), not_null(report_type), accepted_values(report_type), not_null(link), not_null(raw_sha256)
- And test `knf_espi_reports_complete` passes: knf_espi: every day in Silver holds the number of reports the KNF list states for it (listed_for_day; a day of one page states none), and every report sits in the day document of its own day of receipt.

Evidence: warehouse/models/silver/knf_espi/knf_espi_reports.sql, warehouse/models/silver/knf_espi/_knf_espi.yml, ingestion/sources/knf_espi.yaml

## SI-126 silver.knf_pensions_ppk_net_assets `observed`
- Given the newest accepted Bronze data of knf_pensions
- When Silver is built
- Then `silver.knf_pensions_ppk_net_assets` holds: KNF quarterly PPK information (register PLG-018): net asset value of the PPK target-date funds by managing institution and the total ('Suma'), thousand PLN as published, at the end of each quarter from 2020 Q1 to the newest quarter (2026 Q3 in the release of 30 October 2026), from Tabela 2 of the newest release (entity ppk_quarterly). Grain: entity x manager_label x period_year x period_quarter. Header found by its label, years carried from their merged header cells, rows to the 'Suma' row; '-' is cell_status 'no_value' (value null, never 0). Layout and trial run: see the model header and ingestion/sources/knf_pensions.yaml.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(manager_label), not_null(is_total), not_null(period_year), not_null(period_quarter), accepted_values(period_quarter), not_null(cell_status), accepted_values(cell_status), not_null(unit_label), accepted_values(unit_label), not_null(raw_sha256)
- And test `knf_pensions_entities_in_silver` passes: knf_pensions: every workbook in Bronze yields Silver rows. A release whose 'Tabela 2' header the Silver model no longer finds would otherwise leave the source empty silently; returns the entity without Silver rows.
- And test `knf_pensions_ppk_net_assets_complete` passes: knf_pensions: the total row ('Suma') has exactly one value for every quarter from the first to the last, and every manager row has the same quarters as the total. A year header that moves (the years are carried from merged cells) or a lost column fails here instead of shifting values to another …

Evidence: warehouse/models/silver/knf_pensions/knf_pensions_ppk_net_assets.sql, warehouse/models/silver/knf_pensions/_knf_pensions.yml, ingestion/sources/knf_pensions.yaml

## SI-127 silver.knf_warnings_entries `observed`
- Given the newest accepted Bronze data of knf_warnings
- When Silver is built
- Then `silver.knf_warnings_entries` holds: KNF public warning list (register PLG-019), from bronze.knf_warnings_entries: every landed copy of the list page (accumulating snapshot). Grain: source_version x section_key x lp (the entry's number in its legal-basis section). Section title and key, identifier kind, KRS numbers, prosecutor's office as listed and its level, whether a final ruling is mentioned. Entries are notifications of a suspected offence, not findings; no names and no free text. Completeness: tests/knf_warnings_entries_complete.sql.
- And these declared checks hold: unique, not_null(source_version), not_null(snapshot_date), not_null(section_key), not_null(section_title), not_null(lp), not_null(identifier_kind), accepted_values(identifier_kind), not_null(prosecutor_office), not_null(prosecutor_level), accepted_values(prosecutor_level), not_null(final_ruling_mentioned), not_null(raw_sha256)
- And test `knf_warnings_entries_complete` passes: knf_warnings (PLG-019): every copy in Silver holds what the page stated: its entries add up to the page's "Liczba znalezionych ostrzeżeń", each section's entries to the section's count with numbers 1..n and no gap, and Silver is not empty.

Evidence: warehouse/models/silver/knf_warnings/knf_warnings_entries.sql, warehouse/models/silver/knf_warnings/_knf_warnings.yml, ingestion/sources/knf_warnings.yaml

## SI-128 silver.kowr_markets_eu_prices `observed`
- Given the newest accepted Bronze data of kowr_markets
- When Silver is built
- Then `silver.kowr_markets_eu_prices` holds: KOWR weekly grain report (register PLS-033), table "Ceny zakupu zbóż w krajach UE": purchase prices of wheat, barley and maize in EUR/t in the 27 member states and the EU average, per report week (Monday to Sunday). Stated source Komisja Europejska (stated_source). "-", "0" and a cell whose PLN price disagrees with its EUR price keep value null (value_flag). Per period the table names (one week, once two; often the week before the report's); a period in two reports keeps the newer report. Weekly, so Silver only (no weekly fact model in curated Gold). Grain: commodity_code x country_name x period_start. History from the week 20-26.03.2023.
- And these declared checks hold: unique, not_null(commodity_code), accepted_values(commodity_code), not_null(country_name), accepted_values(country_name), not_null(period_start), not_null(period_end), not_null(report_week), not_null(unit_code), accepted_values(unit_code), accepted_values(value_flag), not_null(stated_source), not_null(raw_sha256)
- And test `kowr_markets_eu_prices_complete` passes: KOWR EU purchase prices (silver.kowr_markets_eu_prices): every period has the three commodities with the 27 member states and the EU average each (84 rows, a price or a flag). Returns the periods with another shape.

Evidence: warehouse/models/silver/kowr_markets/kowr_markets_eu_prices.sql, warehouse/models/silver/kowr_markets/_kowr_markets.yml, ingestion/sources/kowr_markets.yaml

## SI-129 silver.kowr_markets_exchange_offers `observed`
- Given the newest accepted Bronze data of kowr_markets
- When Silver is built
- Then `silver.kowr_markets_exchange_offers` holds: KOWR weekly grain report (register PLS-033), table "Ceny wybranych zbóż na krajowych giełdach towarowych": minimum, maximum and average sale offers in zł/t on Polish commodity exchanges, per commodity and the period the table names (Monday to Sunday). Stated source: national commodity exchanges (stated_source; null where a report prints none). "-" keeps a price null; an average outside its minimum and maximum keeps all three null (value_flag). A period in two reports keeps the newer report. Weekly, so Silver only. Grain: commodity_name x period_start. History from the week 20-26.03.2023.
- And these declared checks hold: unique, not_null(commodity_name), accepted_values(commodity_name), not_null(period_start), not_null(period_end), not_null(report_week), not_null(unit_code), accepted_values(unit_code), accepted_values(value_flag), not_null(cells), accepted_values(cells), not_null(raw_sha256)
- And test `kowr_markets_exchange_offers_complete` passes: KOWR commodity exchange offers (silver.kowr_markets_exchange_offers): every period has at least one commodity with an average offer or a flag, as Bronze accepts a table only with at least one commodity row; a column the Silver model stops reading leaves a period without prices and fails here.

Evidence: warehouse/models/silver/kowr_markets/kowr_markets_exchange_offers.sql, warehouse/models/silver/kowr_markets/_kowr_markets.yml, ingestion/sources/kowr_markets.yaml

## SI-130 silver.kowr_markets_fob_prices `observed`
- Given the newest accepted Bronze data of kowr_markets
- When Silver is built
- Then `silver.kowr_markets_fob_prices` holds: KOWR weekly grain report (register PLS-033), table "Eksportowe ceny zbóż na rynkach zagranicznych (na bazie FOB)": export prices FOB in EUR/t of milling wheat, feed barley and maize by export market, as of the quotation date the table names (one date per report). Stated source KE, EBC, NBP (stated_source). "-", a lone "0" and a row whose zł/t price disagrees with its EUR price keep value null (value_flag); a quotation date printed by two reports keeps the newer report. Grain: commodity_code x market_code x quote_date. History from the quotation of 29.03.2023 (report week 20-26.03.2023).
- And these declared checks hold: unique, not_null(commodity_code), accepted_values(commodity_code), not_null(market_code), accepted_values(market_code), not_null(area_code), accepted_values(area_code), not_null(quote_date), not_null(report_week), not_null(unit_code), accepted_values(unit_code), accepted_values(value_flag), not_null(stated_source), not_null(raw_sha256)
- And test `kowr_markets_fob_prices_complete` passes: KOWR FOB export prices (silver.kowr_markets_fob_prices): every quotation date carries the three commodity groups (milling wheat, feed barley, maize), with or without a price, as Bronze accepts only reports that print all three.

Evidence: warehouse/models/silver/kowr_markets/kowr_markets_fob_prices.sql, warehouse/models/silver/kowr_markets/_kowr_markets.yml, ingestion/sources/kowr_markets.yaml

## SI-131 silver.kprm_work_list_drafts `observed`
- Given the newest accepted Bronze data of kprm_work_list
- When Silver is built
- Then `silver.kprm_work_list_drafts` holds: Work list of the Council of Ministers (register PLG-034, #491; CSV of https://www.gov.pl/web/premier/wplip-rm, CC BY-SA 4.0): one row per government draft of the newest landed list. Grain: draft_number (Numer projektu). Text as published; status_key from Status realizacji (empty = in_progress); published_at from Data publikacji; planned_adoption_text is a plan in free text, kept as published. History: drafts published from 21 Dec 2023 (1,551 on 26 Nov 2026, Dev trial in ingestion/sources/kprm_work_list.yaml).
- And these declared checks hold: not_null(draft_number), unique(draft_number), not_null(title), not_null(document_kind), accepted_values(document_kind), not_null(document_type), accepted_values(document_type), not_null(status_key), accepted_values(status_key), not_null(published_at), not_null(published_on), not_null(raw_sha256)
- And test `kprm_work_list_drafts_complete` passes: kprm_work_list (PLG-034): every row of the newest work-list file is in Silver (source_row_number 1..n without a gap, so a dropped row fails here) and the list is not empty. One test per Silver model (it reads no other model).

Evidence: warehouse/models/silver/kprm_work_list/kprm_work_list_drafts.sql, warehouse/models/silver/kprm_work_list/_kprm_work_list.yml, ingestion/sources/kprm_work_list.yaml

## SI-132 silver.krus_benefits `observed`
- Given the newest accepted Bronze data of krus
- When Silver is built
- Then `silver.krus_benefits` holds: KRUS pensions and benefits paid (newest workbook): one row per period × benefit type × measure, quarters (Q) and years (A) since 2020. benefit_key: all, old_age, disability, disability_accident, survivors, survivors_accident, gbrz (agricultural structural pension), parental_supplementary, civilian_blind_war_victims. measure beneficiaries (average monthly number of persons) or avg_benefit_pln (average monthly benefit, zloty). footnote keeps the period's footnote mark: from III quarter 2025 (mark 2) survivors' pensions include those paid together with old-age and disability pensions, a break in the series.
- And these declared checks hold: unique, not_null(period_type), accepted_values(period_type), not_null(period_start), not_null(benefit_key), accepted_values(benefit_key), not_null(measure), accepted_values(measure), not_null(value), not_null(raw_sha256)

Evidence: warehouse/models/silver/krus/krus_benefits.sql, warehouse/models/silver/krus/_krus.yml, ingestion/sources/krus.yaml

## SI-133 silver.lasy_bdl_districts `observed`
- Given the newest accepted Bronze data of lasy_bdl
- When Silver is built
- Then `silver.lasy_bdl_districts` holds: Lasy Państwowe Bank Danych o Lasach (register PL-ENV-018; licence unresolved, internal): forest districts (nadleśnictwa) of the newest download of the WFS layer BDL:Nadleśnictwa. Grain: district_code (RDLP code and the district's code within it, region_code-inspectorate_code). Forest address, name (an organisational unit), data year, planar area of the territorial range in EPSG:2180 (m², computed from the geometry: the layer has no area attribute), centroid and point on the surface (EPSG:4326 degrees); snapshot_date = download date. Current state only (the WFS keeps no history). Completeness: tests/lasy_bdl_districts_complete.sql. Trial run on the branch.
- And these declared checks hold: unique(district_code), not_null(district_code), not_null(region_code), accepted_values(region_code), not_null(inspectorate_code), not_null(forest_address), not_null(name), not_null(data_year), not_null(area_m2), not_null(point_lon), not_null(point_lat), not_null(snapshot_date), not_null(raw_sha256)
- And test `lasy_bdl_districts_complete` passes: Lasy Państwowe BDL (silver.lasy_bdl_districts): the layer is present and not cut short. The WFS answered 429 forest districts on 26 Nov 2026 (Dev probe 45896744643, resultType=hits the same); fewer than 400 (a truncated response that still passed the Bronze layout checks) fails here.

Evidence: warehouse/models/silver/lasy_bdl/lasy_bdl_districts.sql, warehouse/models/silver/lasy_bdl/_lasy_bdl.yml, ingestion/sources/lasy_bdl.yaml

## SI-134 silver.lasy_bdl_regions `observed`
- Given the newest accepted Bronze data of lasy_bdl
- When Silver is built
- Then `silver.lasy_bdl_regions` holds: Lasy Państwowe Bank Danych o Lasach (register PL-ENV-018; licence unresolved, internal): regional directorates of the State Forests (RDLP) of the newest download of the WFS layer BDL:RDLP. Grain: region_code. Name as published (upper case), data year, planar area of the territorial range in EPSG:2180 (m², computed from the geometry), centroid and point on the surface (EPSG:4326 degrees); snapshot_date = download date. Completeness: tests/lasy_bdl_regions_complete.sql. Trial run on the branch.
- And these declared checks hold: unique(region_code), not_null(region_code), accepted_values(region_code), not_null(name), not_null(data_year), not_null(area_m2), not_null(point_lon), not_null(point_lat), not_null(snapshot_date), not_null(raw_sha256)
- And test `lasy_bdl_regions_complete` passes: Lasy Państwowe BDL (silver.lasy_bdl_regions): all 17 regional directorates of the State Forests are present (Dev probe 45896744643: resultType=hits 17 on 26 Nov 2026).

Evidence: warehouse/models/silver/lasy_bdl/lasy_bdl_regions.sql, warehouse/models/silver/lasy_bdl/_lasy_bdl.yml, ingestion/sources/lasy_bdl.yaml

## SI-135 silver.mf_jst_budget_summary `observed`
- Given the newest accepted Bronze data of mf_jst_budgets
- When Silver is built
- Then `silver.mf_jst_budget_summary` holds: Ministry of Finance local-government budget summaries (register PLG-010): national totals per unit type (jst = all units, gminy, miasta = cities with powiat rights, powiaty, wojew = voivodeships, zwiazki = unions) and quarter, year to date, in PLN, from the newest copy of each summary workbook (bronze.mf_jst_budgets_cells). Grain: unit_type x period_date x section x item_label x item_occurrence x measure_code. DW workbooks: plan (after changes) and executed amounts of revenue, expenditure and financing items; ZN workbooks: totals of liabilities (E codes) and receivables (N codes). History from 2022 Q1 (the summaries on the year pages).
- And these declared checks hold: unique, not_null(unit_type), accepted_values(unit_type), not_null(period_date), not_null(section), accepted_values(section), not_null(item_label), not_null(measure_code), accepted_values(measure_code), not_null(value_pln), not_null(raw_sha256)

Evidence: warehouse/models/silver/mf_jst_budgets/mf_jst_budget_summary.sql, warehouse/models/silver/mf_jst_budgets/_mf_jst_budgets.yml, ingestion/sources/mf_jst_budgets.yaml

## SI-136 silver.mrirw_zsrir_prices `observed`
- Given the newest accepted Bronze data of mrirw_zsrir
- When Silver is built
- Then `silver.mrirw_zsrir_prices` holds: MRiRW ZSRIR market bulletins (zsrir.minrol.gov.pl, register PLS-032): monthly average purchase prices, Poland, from the monthly sheet of the newest XLSX issue of the cereals, milk and pork bulletins. Grain: one row per market x product_code x period_start (first day of the month). Values, unit and currency as published (unit from the sheet title); cells without a price ('---', 'nld', ...) keep value null and their text in value_flag (201 cereals cells: '---' 200, '--' 1). History: milk 2004-04, cereals 2006-11, pigs 2022-01 (the pork sheet shows the last five years) to 2026-10; 3,208 rows in Dev trial 45705794335.
- And these declared checks hold: unique, not_null(market), accepted_values(market), not_null(product_code), not_null(period_start), not_null(frequency), accepted_values(frequency), not_null(unit_code), not_null(raw_sha256)
- And test `mrirw_zsrir_entities_in_silver` passes: MRiRW ZSRIR: every market bulletin in Bronze (entity = cereals, milk, pork) yields Silver rows with a price. A monthly sheet or grid header the Silver model no longer finds would otherwise drop that market silently; returns the entities without a priced Silver row.
- And test `mrirw_zsrir_prices_complete` passes: mrirw_zsrir (silver.mrirw_zsrir_prices): each of the three markets is in Silver, and every product has a row (a price or a flagged cell) for every month between its first and its last month. A bulletin whose monthly sheet stops matching, or a grid read with a wrong row or column, fails here instead …

Evidence: warehouse/models/silver/mrirw_zsrir/mrirw_zsrir_prices.sql, warehouse/models/silver/mrirw_zsrir/_mrirw_zsrir.yml, ingestion/sources/mrirw_zsrir.yaml

## SI-137 silver.mrpips_registered_unemployment `observed`
- Given the newest accepted Bronze data of mrpips_unemployment
- When Silver is built
- Then `silver.mrpips_registered_unemployment` holds: Registered unemployment at the end of each month from MRPiPS / Publiczne Służby Zatrudnienia (register PLS-029), newest version of each month's "statystyki strukturalne" ZIP (bronze.mrpips_unemployment_cells). Grain: period_date x area_code x measure_code x sex_code. area_code = TERYT voivodeship + powiat code (WWPP; 0000 = Poland, WW00 = voivodeship). Measures: unemployed_thousands (thousand_persons) and unemployment_rate (pct) for Poland, voivodeships and powiats from the rate workbook; unemployed_persons (persons, sex T/F/M) for Poland and voivodeships from MRPiPS-01 TAB 2. History from September 2020 (MRPiPS-01 TAB 2 from January 2021): Dev trial 43100663615, 56,202 rows, 68 months.
- And these declared checks hold: unique, not_null(period_date), not_null(entity), not_null(area_code), not_null(area_level), accepted_values(area_level), not_null(measure_code), accepted_values(measure_code), not_null(sex_code), accepted_values(sex_code), not_null(value), not_null(unit_code), accepted_values(unit_code), not_null(raw_sha256)

Evidence: warehouse/models/silver/mrpips_unemployment/mrpips_registered_unemployment.sql, warehouse/models/silver/mrpips_unemployment/_mrpips_unemployment.yml, ingestion/sources/mrpips_unemployment.yaml

## SI-138 silver.mrpips_social_assistance_tables `observed`
- Given the newest accepted Bronze data of mrpips_social_assistance
- When Silver is built
- Then `silver.mrpips_social_assistance_tables` holds: MRPiPS-03 social assistance report (register PLS-031), DZIAŁ 2 row 1 by voivodeship: persons granted a benefit by decision, families and persons in families, Poland and the 16 voivodeships, reference year = report year. Grain: table_code x measure_code x area_name x group_code x period_year. Found by sheet, title and column header (warehouse/macros/gus_tables.sql); value as published, cell_status from the symbols ('X' not applicable has no value). Trial run: see ingestion/sources/mrpips_social_assistance.yaml.
- And these declared checks hold: unique, not_null(table_code), not_null(measure_code), accepted_values(measure_code), not_null(unit_code), not_null(area_name), not_null(group_code), not_null(period_year), not_null(cell_status), accepted_values(cell_status), not_null(raw_sha256)
- And test `mrpips_social_assistance_complete` passes: MRPiPS-03 social assistance (warehouse/macros/gus_tables.sql): every report year from 2019 (the first landed) to the last has each of the three measures for all 17 areas (Poland = RAZEM and the 16 voivodeships). A section, header or label that stops matching in a new year's report fails here.

Evidence: warehouse/models/silver/mrpips_social_assistance/mrpips_social_assistance_tables.sql, warehouse/models/silver/mrpips_social_assistance/_mrpips_social_assistance.yml, ingestion/sources/mrpips_social_assistance.yaml

## SI-139 silver.ms_isws_tables `observed`
- Given the newest accepted Bronze data of ms_isws
- When Silver is built
- Then `silver.ms_isws_tables` holds: Ministry of Justice ISWS multi-year workbooks (register PLG-031), Poland, annual: common courts' cases received, resolved and pending by case type (2011-), average duration of court proceedings in months, total and by court level (2011-), adoption cases (2000-) and notarial acts (1991-). Grain: table_code x measure_code x breakdown_code x period_year. Values as published, found by row label and column header (header comment of the model); '•' (no data) is status missing with no value. Trial run: see ingestion/sources/ms_isws.yaml.
- And these declared checks hold: unique, not_null(table_code), accepted_values(table_code), not_null(measure_code), accepted_values(measure_code), not_null(breakdown_code), accepted_values(breakdown_code), not_null(unit_code), accepted_values(unit_code), not_null(period_year), not_null(cell_status), accepted_values(cell_status), not_null(raw_sha256)
- And test `ms_isws_tables_complete` passes: ISWS multi-year workbooks (warehouse/models/silver/ms_isws/ms_isws_tables.sql): every year from the table's first year to the newest year of any table has every measure x breakdown of that table: caseload 21 (3 measures x total and 6 case types, from 2011), duration 3 (total, regional, district, …

Evidence: warehouse/models/silver/ms_isws/ms_isws_tables.sql, warehouse/models/silver/ms_isws/_ms_isws.yml, ingestion/sources/ms_isws.yaml

## SI-140 silver.ms_krs_entities `observed`
- Given the newest accepted Bronze data of ms_krs
- When Silver is built
- Then `silver.ms_krs_entities` holds: KRS entities from the Open KRS API (Ministry of Justice, terms not established: internal only), newest copy of each Landing part. Grain: krs_number (one row per number asked for). Selection: the KRS numbers GLEIF lists for entities with an LEI, loaded over several runs; not the whole register. Entity-level fields only (register, legal form, registered name, NIP, REGON, seat down to the town, dates, share capital, main PKD code, liquidation and bankruptcy flags); persons, addresses and PESEL are dropped before Landing.
- And these declared checks hold: not_null(krs_number), unique(krs_number), not_null(has_current_extract), accepted_values(register), not_null(requested_on), not_null(raw_sha256)
- And test `ms_krs_entities_complete` passes: Open KRS API (#1362): every record of the newest Bronze copy of each part (extracts_00 … extracts_15) is one Silver row, and every current extract has its register and name. A part whose rows Silver no longer takes, or an answer layout whose header fields stop matching the allowlist paths (both …

Evidence: warehouse/models/silver/ms_krs/ms_krs_entities.sql, warehouse/models/silver/ms_krs/_ms_krs.yml, ingestion/sources/ms_krs.yaml

## SI-141 silver.mz_health_bulletin_sheets `observed`
- Given the newest accepted Bronze data of mz_health_bulletin
- When Silver is built
- Then `silver.mz_health_bulletin_sheets` holds: Every sheet of the newest copy of each XLSX edition of the MZ / CeZ Biuletyn Statystyczny (register PLS-017, #2957) and what Silver does with it. Grain: entity x sheet_name. table_kind from the title (licensed, employed, hospitals, hospital_activity, else null), reference year from the titles, header row, columns and areas checked; status modelled (read by mz_health_bulletin_tables), not_modelled (kept in Bronze; reason says why) or rejected (a modelled table kind whose layout changed; reason says how). A rejected sheet fails the status test.
- And these declared checks hold: unique, not_null(entity), not_null(edition_year), not_null(sheet_name), accepted_values(table_kind), not_null(status), accepted_values(status), not_null(raw_sha256)
- And test `mz_health_bulletin_sheets_complete` passes: mz_health_bulletin (models/silver/mz_health_bulletin): every edition from 2019 (the first XLSX edition) to the newest landed has sheets, and each has at least one modelled sheet of each of the four table kinds.

Evidence: warehouse/models/silver/mz_health_bulletin/mz_health_bulletin_sheets.sql, warehouse/models/silver/mz_health_bulletin/_mz_health_bulletin.yml, ingestion/sources/mz_health_bulletin.yaml

## SI-142 silver.mz_health_bulletin_tables `observed`
- Given the newest accepted Bronze data of mz_health_bulletin
- When Silver is built
- Then `silver.mz_health_bulletin_tables` holds: MZ / Centrum e-Zdrowia Biuletyn Statystyczny (register PLS-017, #2957): four tables of every XLSX edition (2019-2025 = reference years 2018-2024), Poland and the 16 voivodeships: health workers licensed to practise (doctors, dentists, nurses, midwives; 31 December), health workers employed in health care establishments (persons by primary workplace, 31 December; nine professions), general hospitals and beds, general hospital activity (inpatient cases, patient-days in thousands, average stay, bed use). Counts and rates per 10,000 population as published. Grain: edition_year x table_kind x profession_code x measure_code x area_name (one reference year per edition and table kind, read from the table titles). is_latest_edition marks the newest edition of a key x reference year (Gold reads only those).
- And these declared checks hold: unique, not_null(edition_year), not_null(table_kind), accepted_values(table_kind), not_null(profession_code), accepted_values(profession_code), not_null(measure_code), accepted_values(measure_code), not_null(unit_code), accepted_values(unit_code), not_null(area_name), not_null(period_year), not_null(cell_status), accepted_values(cell_status) and 2 more
- And test `mz_health_bulletin_tables_complete` passes: mz_health_bulletin (models/silver/mz_health_bulletin): every reference year from 2018 (edition 2019, the first landed) to the newest has each of the 35 modelled measures for all 17 areas (Poland and the 16 voivodeships) in its latest edition, except what the source did not publish: licensed doctors …

Evidence: warehouse/models/silver/mz_health_bulletin/mz_health_bulletin_tables.sql, warehouse/models/silver/mz_health_bulletin/_mz_health_bulletin.yml, ingestion/sources/mz_health_bulletin.yaml

## SI-143 silver.nbp_banking_capital_adequacy `observed`
- Given the newest accepted Bronze data of nbp_banking
- When Silver is built
- Then `silver.nbp_banking_capital_adequacy` holds: NBP capital adequacy of the banking sector (PLG-038, COREP ITS, capital_adequacy_corep_its.xlsx): every value of the sheets Capital_Ratio (own funds, CET1 and Tier 1 capital, total risk exposure amount and its credit, operational and market components, total capital, CET1 and Tier 1 ratios) and Own_Funds (CET1 components, Additional Tier 1 and Tier 2 capital), quarterly from 2014Q1, Poland's banking sector. Grain: sheet_name x item_code x period_date. Values as stored (PLN million, per cent), never rescaled; a cell left empty for statistical confidentiality is no row. Layout and trial run: see the model header and ingestion/sources/nbp_banking.yaml.
- And these declared checks hold: unique, not_null(sheet_name), accepted_values(sheet_name), not_null(item_code), accepted_values(item_code), not_null(unit_code), accepted_values(unit_code), not_null(frequency), accepted_values(frequency), not_null(period_month), accepted_values(period_month), not_null(period_date), not_null(value), not_null(cell_status) and 2 more
- And test `nbp_banking_capital_adequacy_complete` passes: nbp_banking capital adequacy: every quarter between a sheet's first and last has values, and every item of the sheet Capital_Ratio has a value for every quarter of the sheet. Own_Funds items may miss a quarter (cells left empty for statistical confidentiality, the sheet's note), so only their …
- And test `nbp_banking_entities_in_silver` passes: nbp_banking: every workbook (entity) in Bronze yields Silver rows from its data sheets. A sheet whose period column or headings the Silver models no longer find would otherwise drop out silently; returns the entity and data sheet without Silver rows.

Evidence: warehouse/models/silver/nbp_banking/nbp_banking_capital_adequacy.sql, warehouse/models/silver/nbp_banking/_nbp_banking.yml, ingestion/sources/nbp_banking.yaml

## SI-144 silver.nbp_banking_credit_survey `observed`
- Given the newest accepted Bronze data of nbp_banking
- When Silver is built
- Then `silver.nbp_banking_credit_survey` holds: NBP senior loan officer opinion survey (PLG-044, source-net.xlsx and source-dif.xlsx): every value of the sheet Time series of both workbooks, one survey a quarter from the survey of January 2004 (state questions from 2003Q4): 17 questions on credit standards, terms, the factors behind them and loan demand, for enterprises (questions 1-7) and households (8-17), each item as a net percentage (statistic_code net) and a diffusion index (diffusion), stored as fractions (0.25 = 25%). State questions (horizon S) are dated by the quarter they describe, prediction questions (P) by the quarter they ask about, the quarter the survey is run in. Grain: statistic_code x question_no x item_code x period_date. Values as stored; an empty cell is no row.
- And these declared checks hold: unique, not_null(statistic_code), accepted_values(statistic_code), not_null(question_no), accepted_values(question_no), not_null(horizon), accepted_values(horizon), not_null(item_code), not_null(unit_code), accepted_values(unit_code), not_null(frequency), accepted_values(frequency), not_null(period_date), not_null(value) and 3 more
- And test `nbp_banking_credit_survey_complete` passes: nbp_banking senior loan officer survey: every statistic x question x item has a value for every quarter between its first and last, all series of one horizon cover the same quarters, and the net and diffusion files hold the same series.
- And test `nbp_banking_entities_in_silver` passes: nbp_banking: every workbook (entity) in Bronze yields Silver rows from its data sheets. A sheet whose period column or headings the Silver models no longer find would otherwise drop out silently; returns the entity and data sheet without Silver rows.

Evidence: warehouse/models/silver/nbp_banking/nbp_banking_credit_survey.sql, warehouse/models/silver/nbp_banking/_nbp_banking.yml, ingestion/sources/nbp_banking.yaml

## SI-145 silver.nbp_banking_sector `observed`
- Given the newest accepted Bronze data of nbp_banking
- When Silver is built
- Then `silver.nbp_banking_sector` holds: NBP banking sector financial data (PLG-037): every value of the 18 sheets of dane_sektora_bankowego_EN.xlsx (assets, loans and advances by sector, purpose and currency, impairment by stage, car loans, mortgages, debt instruments, liabilities, deposits, income statement cumulated from January) and of the 2 sheets of pozycje_pozabilansowe_OTC_EN.xlsx (OTC interest-rate and foreign-exchange derivatives, notional amounts), monthly from 2018-01, and of the 42 data sheets of the four frozen workbooks of 13 Aug 2018 (Loans_and_advances, Liabilities, Income_statement, Derivatives-otc; 2009-03, 2010-03 or 2011-01 to 2017-12), Poland's banking sector. Grain: entity x sheet_name x item_path x period_date; item_code is unique per period too. The item is the column's heading path (merged headings resolved, 'of which:' read with the heading on its left; see the model header).
- And these declared checks hold: unique, unique, not_null(entity), accepted_values(entity), not_null(sheet_name), not_null(sheet_title), not_null(item_code), not_null(item_path), not_null(unit_code), accepted_values(unit_code), not_null(frequency), accepted_values(frequency), not_null(period_date), accepted_values(period_marker) and 4 more
- And test `nbp_banking_entities_in_silver` passes: nbp_banking: every workbook (entity) in Bronze yields Silver rows from its data sheets. A sheet whose period column or headings the Silver models no longer find would otherwise drop out silently; returns the entity and data sheet without Silver rows.
- And test `nbp_banking_sector_complete` passes: nbp_banking banking sector data (PLG-037): in the two current workbooks every month between a sheet's first and last has values, and the four quarterly frozen sheets (Loans-19 to Loans-22) have every quarter.

Evidence: warehouse/models/silver/nbp_banking/nbp_banking_sector.sql, warehouse/models/silver/nbp_banking/_nbp_banking.yml, ingestion/sources/nbp_banking.yaml

## SI-146 silver.nbp_bop_observations `observed`
- Given the newest accepted Bronze data of nbp_bop
- When Silver is built
- Then `silver.nbp_bop_observations` holds: NBP balance of payments of Poland (bop_m monthly, bop_q quarterly, register PLG-002) and international investment position (iip_q quarterly, PLG-003) from bronze.nbp_bop_cells (shared xlsx_cells shape): one row per workbook × currency (PLN, EUR, USD) × item × period of the newest version of each workbook, history from 2004. value is in million units of the currency; item_code is fixed by rule (English label slug, prefixed by block head and, for the IIP, by assets / liabilities) and checked against the expected list (tests/nbp_bop_items.sql); cells outside the period grid or not numbers fail tests/nbp_bop_unplaced.sql.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(currency), accepted_values(currency), not_null(frequency), accepted_values(frequency), not_null(item_code), not_null(raw_sha256)
- And test `nbp_bop_items` passes: NBP balance of payments (silver.nbp_bop_observations): every workbook × currency holds exactly the expected items. A code outside the list (a renamed or new NBP label) or a missing item fails, so a key that Gold reads never changes silently.
- And test `nbp_bop_unplaced` passes: NBP balance of payments (silver.nbp_bop_observations): a value cell in an item row outside the period grid (no year or period label above it) or one that is not a number is kept with date_key or value null; any such cell fails here, so a change of the workbook layout is never dropped silently …

Evidence: warehouse/models/silver/nbp_bop/nbp_bop_observations.sql, warehouse/models/silver/nbp_bop/_nbp_bop.yml, ingestion/sources/nbp_bop.yaml

## SI-147 silver.nbp_bop_services `observed`
- Given the newest accepted Bronze data of nbp_bop
- When Silver is built
- Then `silver.nbp_bop_services` holds: NBP international trade in services of Poland by partner and service item (register PLG-048, mhu-dane-en.xlsx on static.nbp.pl, the Data sheet, newest version): one row per flow (Credit = exports, Debit = imports, Net) x year x partner x EBOPS item with a value, 2010 onwards, million PLN as published. Grain: flow x year x partner_name x item_code. A record without a value is no row; codes as published. Layout: see the model header.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(flow), accepted_values(flow), not_null(date_key), not_null(partner_name), accepted_values(partner_name), not_null(item_code), accepted_values(item_code), not_null(item_name), not_null(unit_code), accepted_values(unit_code), not_null(frequency) and 5 more
- And test `nbp_bop_services_complete` passes: nbp_bop (PLG-048): one test per Silver model. Every record of the newest services workbook in Bronze that has a value (Data sheet, row 2 on, column F) is a row of silver.nbp_bop_services, so a moved or renamed header column (no row at all) or a lost record fails; and each item code has one item …

Evidence: warehouse/models/silver/nbp_bop/nbp_bop_services.sql, warehouse/models/silver/nbp_bop/_nbp_bop.yml, ingestion/sources/nbp_bop.yaml

## SI-148 silver.nbp_financial_accounts `observed`
- Given the newest accepted Bronze data of nbp_financial
- When Silver is built
- Then `silver.nbp_financial_accounts` holds: NBP financial accounts (PLG-039): every value of the long tables of krf_szeregi.xlsx (entity krf_series: quarterly stocks from Q4 2003 and transactions from 2004, by sector), KRF_w-t-w_Szeregi.xlsx (krf_wtw_series: quarterly from-whom-to-whom stocks from Q4 2012, by debtor and creditor sector) and rrf_szeregi.xlsx (rrf_series: annual, consolidated and non-consolidated, from 2003). Grain: entity x consolidation x data_type x item x instrument x sector x debtor x creditor x period_date, one frequency per entity (Q, A); a column an entity does not have is 'none'. Codes as printed (ESA 2010 instruments and sectors); million PLN as stored, never rescaled; NBP's printed zeros kept; an empty cell is no row. Layout and probe run: see the model header and ingestion/sources/nbp_financial.yaml.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(consolidation), accepted_values(consolidation), not_null(data_type), accepted_values(data_type), not_null(item), accepted_values(item), not_null(instrument), accepted_values(instrument), not_null(sector), accepted_values(sector), not_null(debtor) and 12 more
- And test `nbp_financial_accounts_complete` passes: nbp_financial financial accounts: every series (entity x consolidation x data type x item x instrument x sector x debtor x creditor) has a value for every quarter or year between its first and last period, and reaches the newest period of its file (in the files of 21 Oct 2026 every series does: …
- And test `nbp_financial_entities_in_silver` passes: nbp_financial: every workbook (entity) in Bronze yields Silver rows, and each of the six statistical sheets of the investment funds workbook does. A file or sheet whose header the Silver models no longer find would otherwise drop out silently; returns the entity and sheet without Silver rows.

Evidence: warehouse/models/silver/nbp_financial/nbp_financial_accounts.sql, warehouse/models/silver/nbp_financial/_nbp_financial.yml, ingestion/sources/nbp_financial.yaml

## SI-149 silver.nbp_financial_investment_funds `observed`
- Given the newest accepted Bronze data of nbp_financial
- When Silver is built
- Then `silver.nbp_financial_investment_funds` holds: NBP investment funds statistics (PLG-040): every value cell of the sheets Tab.1 to Tab.6 of investment-funds-statistics-quaterly-data.xlsx, quarterly from Q2 2010: Tab.1 entities of the investment funds' market (counts), Tab.2 assets, liabilities and net asset value of selected groups of funds, Tab.3 to Tab.5 the same for open-end, specialised open-end and closed-end funds by instrument and holder, Tab.6 sales and redemptions of fund units by investment policy (million PLN). Grain: sheet_name x item_code x period_date. item_code is the sheet and the item's path of labels (parents found by indentation, model header); nested items are never to be summed with their parents. Values as stored; '*' (confidential) and '(.)' (no information) are rows with cell_status confidential / not_available and no value, never 0; an empty cell is no row.
- And these declared checks hold: unique, not_null(sheet_name), accepted_values(sheet_name), not_null(item_code), not_null(item_path), not_null(frequency), accepted_values(frequency), not_null(period_date), not_null(unit_code), accepted_values(unit_code), not_null(cell_status), accepted_values(cell_status), not_null(is_estimated), not_null(raw_sha256)
- And test `nbp_financial_entities_in_silver` passes: nbp_financial: every workbook (entity) in Bronze yields Silver rows, and each of the six statistical sheets of the investment funds workbook does. A file or sheet whose header the Silver models no longer find would otherwise drop out silently; returns the entity and sheet without Silver rows.
- And test `nbp_financial_investment_funds_complete` passes: nbp_financial investment funds: every item of a sheet has a cell (a value or a marker) in every quarter column of the sheet, and the quarters of a sheet are consecutive. In the file of 16 Nov 2026 every item row is filled from Q2 2010 to Q3 2026 (66 quarters).

Evidence: warehouse/models/silver/nbp_financial/nbp_financial_investment_funds.sql, warehouse/models/silver/nbp_financial/_nbp_financial.yml, ingestion/sources/nbp_financial.yaml

## SI-150 silver.nbp_fx_rates `observed`
- Given the newest accepted Bronze data of nbp
- When Silver is built
- Then `silver.nbp_fx_rates` holds: NBP exchange rates (tables A, B, C) from bronze.nbp_observations: newest version of every table-quarter, typed. PLN per 1 unit of currency. Table A/B carry mid_rate, table C bid_rate/ask_rate and trading_date. Grain: table × effective date × currency (a currency the source repeats with identical values is kept once; differing published values for one key are counted in published_variants).
- And these declared checks hold: unique, not_null(table_code), accepted_values(table_code), not_null(effective_date), not_null(currency_code), not_null(raw_sha256), accepted_values(published_variants)

Evidence: warehouse/models/silver/nbp/nbp_fx_rates.sql, warehouse/models/silver/nbp/_nbp.yml, ingestion/sources/nbp.yaml

## SI-151 silver.nbp_gold_fixings `observed`
- Given the newest accepted Bronze data of nbp
- When Silver is built
- Then `silver.nbp_gold_fixings` holds: NBP gold price, PLN per gram of 1000-fineness gold, one row per effective date.
- And these declared checks hold: not_null(effective_date), unique(effective_date), not_null(price_pln_per_gram)

Evidence: warehouse/models/silver/nbp/nbp_gold_fixings.sql, warehouse/models/silver/nbp/_nbp.yml, ingestion/sources/nbp.yaml

## SI-152 silver.nbp_markets_auction_yields `observed`
- Given the newest accepted Bronze data of nbp_markets
- When Silver is built
- Then `silver.nbp_markets_auction_yields` holds: NBP yields on Treasury securities at primary auctions (PLG-043, rynki.xlsx on static.nbp.pl): the yield at the stop price of the last primary auction of each Treasury bill and bond line, per cent, with the auction date, from every landed copy of the table (each copy is a snapshot; the history is the copies kept from 1 Dec 2026). Grain: line_code x auction_date (the newest copy holding it; snapshots and values_seen count the copies and their distinct values). Poland. Layout and trial run: see the model header and ingestion/sources/nbp_markets.yaml.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(line_code), not_null(security_type), accepted_values(security_type), not_null(term), accepted_values(term), not_null(auction_date), not_null(unit_code), accepted_values(unit_code), not_null(frequency), accepted_values(frequency), not_null(value) and 4 more
- And test `nbp_markets_auction_yields_complete` passes: nbp_markets (PLG-043): one test per Silver model. Every line of the newest copy is in Silver with the newest copy's auction date (a line of the newest copy that Silver lost fails). Copies that disagree on a value are a warning on values_seen in _nbp_markets.yml. Returns the counts when they differ.
- And test `nbp_markets_entities_in_silver` passes: nbp_markets (PLG-043): every copy (raw_sha256) of the table in Bronze yields Silver rows. A copy whose header row or lines the Silver model no longer finds would otherwise drop out silently; returns the copy.

Evidence: warehouse/models/silver/nbp_markets/nbp_markets_auction_yields.sql, warehouse/models/silver/nbp_markets/_nbp_markets.yml, ingestion/sources/nbp_markets.yaml

## SI-153 silver.nbp_monetary_policy_rates `observed`
- Given the newest accepted Bronze data of nbp_monetary_policy
- When Silver is built
- Then `silver.nbp_monetary_policy_rates` holds: NBP central bank interest rates by month (PLG-042, yearly files Instrumenty22a.xlsx to Instrumenty26a.xlsx on static.nbp.pl): refinancing, rediscount, lombard, deposit, discount and reference rates, the reserve requirement ratios on deposits and on repo funds, and the interest rate on required reserves, per cent per annum, the rate in force at the end of each month, 2022-01 to the newest month of the current year, Poland. Grain: item_code x period_date. Values as stored; a month not yet published is no row. Layout and trial run: see the model header and ingestion/sources/nbp_monetary_policy.yaml.
- And these declared checks hold: unique, not_null(entity), not_null(item_code), accepted_values(item_code), not_null(unit_code), accepted_values(unit_code), not_null(frequency), accepted_values(frequency), not_null(period_date), not_null(value), not_null(cell_status), accepted_values(cell_status), not_null(raw_sha256)
- And test `nbp_monetary_policy_entities_in_silver` passes: nbp_monetary_policy (PLG-042): every year file (entity) in Bronze yields Silver rows. A file whose 'Item' row, year or month headings the Silver model no longer finds would otherwise drop out silently; returns the entity.
- And test `nbp_monetary_policy_rates_complete` passes: nbp_monetary_policy (PLG-042): every one of the nine items has a value for every month from the first month of the table to the newest month any item has (the files fill all items of a month together). A renamed item, a moved row or a missing year file fails here instead of thinning a series …

Evidence: warehouse/models/silver/nbp_monetary_policy/nbp_monetary_policy_rates.sql, warehouse/models/silver/nbp_monetary_policy/_nbp_monetary_policy.yml, ingestion/sources/nbp_monetary_policy.yaml

## SI-154 silver.nbp_monetary_series `observed`
- Given the newest accepted Bronze data of nbp_monetary
- When Silver is built
- Then `silver.nbp_monetary_series` holds: NBP monetary statistics (PLG-004: M3 and counterparts as stocks, monthly changes and annual growth rates, monetary aggregates M0-M3, reserve money, NBP balance sheet) and MFI and bank balance-sheet statistics (PLG-005: aggregated balance sheet of other MFIs, consolidated balance sheet of MFIs, assets and liabilities of MFIs and of banks, 46 tables each): every value of every sheet of the newest copy of each workbook, monthly from December 1996 (changes from 2004, growth rates from 2005). Grain: entity x sheet_name x table_no x item_code x item_label x period_date. item_code is the column number NBP prints above the data (never the column position); five bank sheets print some numbers twice (code_repeated), so the label is part of the item; values as stored (PLN million or per cent); the published 'n/a' is kept as cell_status 'not_available' with value null, never 0.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(sheet_name), not_null(table_no), accepted_values(table_no), not_null(item_code), not_null(table_title), not_null(item_label), not_null(code_repeated), not_null(unit_code), accepted_values(unit_code), not_null(frequency), accepted_values(frequency) and 4 more
- And test `nbp_monetary_entities_in_silver` passes: nbp_monetary: every data sheet of every workbook in Bronze (a sheet with a month in column 1) yields Silver rows. A sheet whose month column or numbering row the Silver model no longer finds would otherwise drop out silently; returns the entity and sheet without Silver rows.
- And test `nbp_monetary_selected_items` passes: nbp_monetary: each item the Gold build stage selects (warehouse/models/gold_stage/poc_build_nbp_monetary.sql) is in Silver under its sheet, table and published column number with the expected label and unit, and has a value in the newest month of its workbook.
- And test `nbp_monetary_series_complete` passes: nbp_monetary: every item (table x published code x label) has a value cell, a number or the published 'n/a', for every month between its first and last month. A month row or a column that stops matching in a new release fails here instead of thinning a series silently.

Evidence: warehouse/models/silver/nbp_monetary/nbp_monetary_series.sql, warehouse/models/silver/nbp_monetary/_nbp_monetary.yml, ingestion/sources/nbp_monetary.yaml

## SI-155 silver.nbp_payments_cards `observed`
- Given the newest accepted Bronze data of nbp_payments
- When Silver is built
- Then `silver.nbp_payments_cards` holds: NBP payment cards, card transactions, ATMs and acquiring (PLG-045): every value of cards_number.xlsx (cards in issue by type, quarterly from 1998Q4), transactions_number.xlsx and transactions_value.xlsx (number and value of card transactions by card type, cash and cashless, inside and outside Poland, quarterly from 1999Q1 and annual from 1998), ATMs.xlsx (ATMs, CDMs and their transactions, quarterly from 2004Q4 and annual from 2005) and aquiring.xlsx (merchants, outlets, POS terminals and acquired transactions, quarterly from 2015Q2 and annual from 2016). Quarterly and annual sheets are separate rows (frequency Q, A). item_code is the slug of the item's outline path ('debit_cards__cash_transactions__domestic'); share rows end in '__share' (per cent of the parent). Grain: entity x frequency x item_code x period_date.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(frequency), accepted_values(frequency), not_null(item_code), accepted_values(item_code), not_null(unit_code), accepted_values(unit_code), not_null(period_date), not_null(value), not_null(cell_status), accepted_values(cell_status), not_null(raw_sha256)
- And test `nbp_payments_cards_complete` passes: nbp_payments cards: every quarter (Q) or year (A) between a sheet's first and last period has values, and the total of each sheet (cards in issue, transactions, ATMs, merchants) has a value in the sheet's last period.
- And test `nbp_payments_entities_in_silver` passes: nbp_payments: every workbook (entity) and sheet in Bronze yields Silver rows. A sheet whose header row, period labels or item texts the Silver models no longer find would otherwise drop out silently; returns the entity and sheet without Silver rows.

Evidence: warehouse/models/silver/nbp_payments/nbp_payments_cards.sql, warehouse/models/silver/nbp_payments/_nbp_payments.yml, ingestion/sources/nbp_payments.yaml

## SI-156 silver.nbp_payments_cash `observed`
- Given the newest accepted Bronze data of nbp_payments
- When Silver is built
- Then `silver.nbp_payments_cash` holds: NBP banknotes and coins in circulation (PLG-041): every value of structure.xlsx (circulation at the end of the month by denomination in million pieces, and its value in million zł, from January 2007), lodgements-withdrawals.xlsx (volume and value of the banknotes and coins lodged at and withdrawn from NBP in the quarter, from 2007Q1) and frequency-rate.xlsx (frequency rate of return by cycles and by days, rolling four quarters, from 2007Q4). Grain: entity x item_code x period_date (cash_structure monthly, the others quarterly). Values as stored, never rescaled; '-' (a denomination not issued) is no row. Layout and probe: see the model header and ingestion/sources/nbp_payments.yaml.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(item_code), accepted_values(item_code), not_null(unit_code), accepted_values(unit_code), not_null(frequency), accepted_values(frequency), not_null(period_date), not_null(value), not_null(cell_status), accepted_values(cell_status), not_null(raw_sha256)
- And test `nbp_payments_cash_complete` passes: nbp_payments cash: every month (cash_structure) or quarter (cash_flows, cash_return_rate) between a workbook's first and last period has values; every item has a value in every period between its own first and last (500 zł banknotes start in February 2017); and every item reaches its workbook's …
- And test `nbp_payments_entities_in_silver` passes: nbp_payments: every workbook (entity) and sheet in Bronze yields Silver rows. A sheet whose header row, period labels or item texts the Silver models no longer find would otherwise drop out silently; returns the entity and sheet without Silver rows.

Evidence: warehouse/models/silver/nbp_payments/nbp_payments_cash.sql, warehouse/models/silver/nbp_payments/_nbp_payments.yml, ingestion/sources/nbp_payments.yaml

## SI-157 silver.nbp_policy_rates `observed`
- Given the newest accepted Bronze data of nbp_interest_rates
- When Silver is built
- Then `silver.nbp_policy_rates` holds: Official NBP interest rates from bronze.nbp_interest_rate_items: one row per rate and archive date (effective_from: a date on which any NBP rate changed), newest version of the archive file, history from 1998-02-26. rate_pct is percent per year; valid_to is the next archive date listing the same rate (exclusive), null while in force. Rates: ref (reference rate), lom (lombard), dep (deposit, from 2001-12-01), red (rediscount of bills), dys (discount of bills, from 2010-01-01). Names PL/EN from the current-rates file.
- And these declared checks hold: unique, not_null(rate_code), accepted_values(rate_code), not_null(name_en), not_null(effective_from), not_null(rate_pct), not_null(raw_sha256)

Evidence: warehouse/models/silver/nbp_interest_rates/nbp_policy_rates.sql, warehouse/models/silver/nbp_interest_rates/_nbp_interest_rates.yml, ingestion/sources/nbp_interest_rates.yaml

## SI-158 silver.nbp_prices_core_inflation `observed`
- Given the newest accepted Bronze data of nbp_prices
- When Silver is built
- Then `silver.nbp_prices_core_inflation` holds: NBP core inflation indices (PLG-035, core.xlsx): every value of the sheets monthly_data (from January 2001), quarterly_data (from 2001Q1) and annual_data (from 2001): CPI and the four core measures (net of administered prices, net of most volatile prices, net of food and energy prices, 15% trimmed mean), as indices with the same period of the previous year = 100 (annual: annual average) and, on the monthly and quarterly sheets, with the previous period = 100. Grain: sheet_name x index_code x base_code x period_date, one frequency per sheet. Values as stored, never rescaled; an empty cell is no row. Layout and trial run: see the model header and ingestion/sources/nbp_prices.yaml.
- And these declared checks hold: unique, not_null(sheet_name), accepted_values(sheet_name), not_null(index_code), accepted_values(index_code), not_null(base_code), accepted_values(base_code), not_null(unit_code), accepted_values(unit_code), not_null(frequency), accepted_values(frequency), not_null(period_date), not_null(value), not_null(cell_status) and 2 more
- And test `nbp_prices_core_inflation_complete` passes: nbp_prices core inflation: every series (sheet x index x base) has a value for every period between its first and last period (months, quarters or years by sheet). A period row or a column that stops matching in a new release fails here instead of thinning a series silently.
- And test `nbp_prices_entities_in_silver` passes: nbp_prices: every workbook (entity) and sheet in Bronze yields Silver rows. A sheet whose period column or headings the Silver models no longer find would otherwise drop out silently; returns the entity and sheet without Silver rows.

Evidence: warehouse/models/silver/nbp_prices/nbp_prices_core_inflation.sql, warehouse/models/silver/nbp_prices/_nbp_prices.yml, ingestion/sources/nbp_prices.yaml

## SI-159 silver.nbp_prices_inflation_expectations `observed`
- Given the newest accepted Bronze data of nbp_prices
- When Silver is built
- Then `silver.nbp_prices_inflation_expectations` holds: NBP inflation expectations of enterprises (PLG-036, NBP Quick Monitoring survey): every value of the sheet Data, one survey a quarter from 2008Q3: the per cent of firms expecting prices over the next 12 months to rise faster than current inflation, at a similar pace, at a slower pace, to stay the same, to fall, or not knowing, and the balance statistic B = (E1 + 1/2 E2) - (1/2 E4 + E5). The question's wording changed in 2014Q3-2016Q4 and before 2014Q3 (docs/sources/nbp_prices.md). Grain: answer_code x period_date; the survey month (the quarter's last month) is kept. Values as stored; an empty cell is no row.
- And these declared checks hold: unique, not_null(item_code), accepted_values(item_code), not_null(answer_code), accepted_values(answer_code), not_null(unit_code), accepted_values(unit_code), not_null(frequency), accepted_values(frequency), not_null(survey_month), accepted_values(survey_month), not_null(period_date), not_null(value), not_null(cell_status) and 2 more
- And test `nbp_prices_entities_in_silver` passes: nbp_prices: every workbook (entity) and sheet in Bronze yields Silver rows. A sheet whose period column or headings the Silver models no longer find would otherwise drop out silently; returns the entity and sheet without Silver rows.
- And test `nbp_prices_inflation_expectations_complete` passes: nbp_prices inflation expectations: every answer (and the balance) has a value for every quarter between its first and last survey, and every answer covers the same quarters. A survey row or a column that stops matching in a new release fails here instead of thinning a series silently.

Evidence: warehouse/models/silver/nbp_prices/nbp_prices_inflation_expectations.sql, warehouse/models/silver/nbp_prices/_nbp_prices.yml, ingestion/sources/nbp_prices.yaml

## SI-160 silver.nbp_reserves_liquidity `observed`
- Given the newest accepted Bronze data of nbp_reserves
- When Silver is built
- Then `silver.nbp_reserves_liquidity` holds: NBP template on international reserves and foreign currency liquidity (PLG-047, IMF SDDS template, pap.xlsx): every value of the sheets PLN, EUR and USD, 264 template lines by month from January 2017: I official reserve assets and other foreign currency assets, II predetermined and III contingent short-term net drains on foreign currency assets (by residual maturity: total, up to 1 month, 1 to 3 months, 3 months to 1 year), IV memo items. Grain: sheet_name x item_code x maturity_code x period_date. item_code names a line of the template by its place, checked against words of its label (model header); nested lines are separate items, never to be summed with their parents. Million units of the sheet's currency as stored (outflows negative as printed), the gold volume in million fine troy ounces; NBP's zeros kept; an empty cell is no row.
- And these declared checks hold: unique, not_null(sheet_name), accepted_values(sheet_name), not_null(currency_code), accepted_values(currency_code), not_null(item_code), not_null(maturity_code), accepted_values(maturity_code), not_null(item_name), not_null(frequency), accepted_values(frequency), not_null(period_date), not_null(unit_code), accepted_values(unit_code) and 4 more
- And test `nbp_reserves_entities_in_silver` passes: nbp_reserves: every workbook (entity) and currency sheet in Bronze yields Silver rows. A sheet whose header rows the Silver models no longer find would otherwise drop out silently; returns the entity and sheet without Silver rows.
- And test `nbp_reserves_liquidity_complete` passes: nbp_reserves template on reserves and foreign currency liquidity: (1) every line (item x maturity) of every sheet has a value for every month between the sheet's first and last month; (2) the three sheets carry the same 264 lines (the model's list names 111 template lines: 59 without maturity …

Evidence: warehouse/models/silver/nbp_reserves/nbp_reserves_liquidity.sql, warehouse/models/silver/nbp_reserves/_nbp_reserves.yml, ingestion/sources/nbp_reserves.yaml

## SI-161 silver.nbp_reserves_reserve_assets `observed`
- Given the newest accepted Bronze data of nbp_reserves
- When Silver is built
- Then `silver.nbp_reserves_reserve_assets` holds: NBP official reserve assets (PLG-046): every value of the sheets PLN, EUR and USD of rez_m.xlsx (entity reserve_assets_monthly: official reserve assets and their components monetary gold, SDRs, reserve position in the IMF and other reserve assets, month ends from January 1998) and rez_y.xlsx (reserve_assets_annual: official reserve assets at year ends from December 1993). Grain: entity x sheet_name x component_code x period_date, one frequency per entity (M, A). Million units of the sheet's currency, as stored (never converted); is_preliminary where NBP marks the period with '*'; an empty cell is no row. Layout and probe run: see the model header and ingestion/sources/nbp_reserves.yaml.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(sheet_name), accepted_values(sheet_name), not_null(currency_code), accepted_values(currency_code), not_null(component_code), accepted_values(component_code), not_null(frequency), accepted_values(frequency), not_null(period_date), not_null(unit_code), accepted_values(unit_code) and 5 more
- And test `nbp_reserves_entities_in_silver` passes: nbp_reserves: every workbook (entity) and currency sheet in Bronze yields Silver rows. A sheet whose header rows the Silver models no longer find would otherwise drop out silently; returns the entity and sheet without Silver rows.
- And test `nbp_reserves_reserve_assets_complete` passes: nbp_reserves official reserve assets: every series (entity x sheet x component) has a value for every month or year between its first and last period, and the three currency sheets of a workbook cover the same components and periods.

Evidence: warehouse/models/silver/nbp_reserves/nbp_reserves_reserve_assets.sql, warehouse/models/silver/nbp_reserves/_nbp_reserves.yml, ingestion/sources/nbp_reserves.yaml

## SI-162 silver.news_headlines `observed`
- Given the newest accepted Bronze data of news_feeds
- When Silver is built
- Then `silver.news_headlines` holds: News headlines for the topics layer (O32, docs/topics.md) from bronze.news_items: one row per article across every landed copy of every feed, deduplicated by canonical URL, then by outlet and normalised title on the same day (earliest sighting kept). Only title, link, outlet, language and time; never article text. Kept 400 days after publication. published_at is the feed's time in UTC, or the first sighting when the feed gives none (published_from_ingest).
- And these declared checks hold: unique, not_null(headline_id), unique(headline_id), not_null(outlet_key), relationships(outlet_key), not_null(lang), accepted_values(lang), not_null(title), not_null(url), not_null(canonical_url), unique(canonical_url), not_null(published_at), not_null(raw_sha256)

Evidence: warehouse/models/silver/news_feeds/news_headlines.sql, warehouse/models/silver/news_feeds/_news_feeds.yml, ingestion/sources/news_feeds.yaml

## SI-163 silver.nfz_contracts_agreements `observed`
- Given the newest accepted Bronze data of nfz_contracts
- When Silver is built
- Then `silver.nfz_contracts_agreements` holds: NFZ contracts API (register PLS-014, https://api.nfz.gov.pl/app-umw-api/, version 1.2): every agreement the 16 NFZ regional branches list for each landed contract year (scope in ingestion/sources/nfz_contracts.yaml), from the newest copy of each year and branch. Grain: agreement_id (one id per agreement and contract year). Values as published (terms forbid modifying the data): amount_pln is the agreement's value for the year as NFZ states it, a contract ceiling and not expenditure, null where NFZ gives none (service type 12), 0.00 where NFZ publishes 0.00. The provider is its NFZ provider code only; name, NIP, REGON, registry number and place are not loaded (providers include natural persons). Plans by contract product and months are not loaded.
- And these declared checks hold: unique, not_null(agreement_id), not_null(contract_year), not_null(branch_code), accepted_values(branch_code), not_null(service_type_code), not_null(provider_code), not_null(updated_at), not_null(raw_sha256)
- And test `nfz_contracts_providers_complete` passes: NFZ contracts (register PLS-014): silver.nfz_contracts_providers has every branch and provider code of silver.nfz_contracts_agreements with the same number of agreements and contract years, and its presence columns agree with each other. Returns the provider that differs.

Evidence: warehouse/models/silver/nfz_contracts/nfz_contracts_agreements.sql, warehouse/models/silver/nfz_contracts/_nfz_contracts.yml, ingestion/sources/nfz_contracts.yaml

## SI-164 silver.nfz_contracts_providers `observed`
- Given the newest accepted Bronze data of nfz_contracts
- When Silver is built
- Then `silver.nfz_contracts_providers` holds: NFZ contracts API (register PLS-014): healthcare providers holding an NFZ agreement in the landed contract years, from silver.nfz_contracts_agreements. Grain: branch_code x provider_code (NFZ provider codes are per branch). Presence only (first and last contract year, contract years, agreements): no name, NIP, REGON, registry number or place, because providers include natural persons (individual and group practices) and an owner GDPR review is needed before any person-level load. tests/nfz_contracts_providers_complete.sql checks every provider of an agreement is here with the same counts.
- And these declared checks hold: unique, not_null(branch_code), not_null(provider_code), not_null(first_contract_year), not_null(last_contract_year), not_null(agreements)
- And test `nfz_contracts_providers_complete` passes: NFZ contracts (register PLS-014): silver.nfz_contracts_providers has every branch and provider code of silver.nfz_contracts_agreements with the same number of agreements and contract years, and its presence columns agree with each other. Returns the provider that differs.

Evidence: warehouse/models/silver/nfz_contracts/nfz_contracts_providers.sql, warehouse/models/silver/nfz_contracts/_nfz_contracts.yml, ingestion/sources/nfz_contracts.yaml

## SI-165 silver.nfz_ra_monthly_provisions `observed`
- Given the newest accepted Bronze data of nfz_pharmacy_refunds
- When Silver is built
- Then `silver.nfz_ra_monthly_provisions` holds: NFZ statistics API, pharmacy refunds (/monthly-provisions, register PLS-013) from bronze.nfz_ra_monthly_provisions: monthly totals of medicines reimbursed through pharmacies for Poland (no province filter, area_code PL) and the 16 voivodeships (NFZ codes 01-16), without ATC filter (atc_code _T) and for each of the 14 ATC main groups; the five values as published (quantity in packages, refund, donation, contribution_of_patient, value in PLN). Grain: area_code x atc_code x period_start (one entity <area>_<atc> per area x ATC selection, newest download). History 2017-01 to 2024-12, 96 months, 24,480 rows (Dev trial 45789409839). tests/nfz_pharmacy_refunds_entities.sql checks that every declared entity has rows, every Bronze entity yields Silver rows and each holds meta_count months.
- And these declared checks hold: unique, not_null(entity), not_null(area_code), accepted_values(area_code), not_null(atc_code), accepted_values(atc_code), not_null(period_start), not_null(value_status), accepted_values(value_status), not_null(source_version), not_null(raw_sha256)
- And test `nfz_pharmacy_refunds_entities` passes: NFZ pharmacy refunds: every declared entity (macro poc_nfz_pharmacy_refunds_entities, the list the extractor lands) has Silver rows and every Silver entity is declared; every Bronze entity yields Silver rows; each entity holds exactly the months the API announced (meta.count of its newest …
- And test `nfz_pharmacy_refunds_partition` passes: An error since the full load of Dev trial 45789409839 returned 0 rows (15 selections x 96 months; #3005 review). NFZ pharmacy refunds: the 16 voivodeships partition Poland. For every ATC selection and month, the sum over the provinces of each published value equals the unfiltered national value …

Evidence: warehouse/models/silver/nfz_pharmacy_refunds/nfz_ra_monthly_provisions.sql, warehouse/models/silver/nfz_pharmacy_refunds/_nfz_pharmacy_refunds.yml, ingestion/sources/nfz_pharmacy_refunds.yaml

## SI-166 silver.nfz_services_basic_data `observed`
- Given the newest accepted Bronze data of nfz_services
- When Silver is built
- Then `silver.nfz_services_basic_data` holds: NFZ statistics API, services: the basic-data table ("Dane ogólne") of each loaded benefit and period, for Poland (area_code PL) and the 16 NFZ regional branches (area_code 01-16, NFZ numbering), from bronze.nfz_services_basic_data, newest copy of each benefit. Grain: catalog × benefit_code × period_start × period_end × area_code (for the records the API gives once per table and area, area_records = 1; every record is unique by entity × table_id × area_code × source_row_number). Whole-year tables 2009-2024 (period_kind 'year') and part-year tables where a benefit changed within a year ('part_year'). Values as published (counts, per cent, ratio, days, PLN, points), every value a double so decimal text is never rounded; null where the API publishes none.
- And these declared checks hold: unique, unique, not_null(catalog), accepted_values(catalog), not_null(benefit_code), not_null(table_id), not_null(year), not_null(period_kind), accepted_values(period_kind), not_null(period_start), not_null(period_end), not_null(area_code), accepted_values(area_code), not_null(area_records) and 1 more
- And test `nfz_services_gold_benefits` passes: NFZ services: (1) every benefit with a published Polish whole-year number of hospitalisations in silver.nfz_services_basic_data has that series in gold.build_nfz_services, and (2) every JGP group of poc_nfz_services_detail() (the KPI groups) is loaded in Silver, so a product code that NFZ retires …
- And test `nfz_services_repeated_areas` passes: NFZ services: tables whose basic-data answer gives one area (Poland or an NFZ branch) more than once. Silver keeps every such record (area_records > 1) and does not choose between them; Gold leaves them out.
- And test `nfz_services_tables_in_silver` passes: NFZ services: every basic-data table with records in the newest Bronze copy of a benefit has its rows in silver.nfz_services_basic_data (Poland and each branch record), so no landed table is lost between the layers. Returns each entity × table × area that is in Bronze and not in Silver.

Evidence: warehouse/models/silver/nfz_services/nfz_services_basic_data.sql, warehouse/models/silver/nfz_services/_nfz_services.yml, ingestion/sources/nfz_services.yaml

## SI-167 silver.nfz_services_benefits `observed`
- Given the newest accepted Bronze data of nfz_services
- When Silver is built
- Then `silver.nfz_services_benefits` holds: NFZ statistics API, services (register PLS-012, terms https://api.nfz.gov.pl/app-stat-api-jgp/terms): the benefit dictionary of the five catalogs from bronze.nfz_services_benefits, newest copy of each catalog. Grain: catalog × benefit_code (NFZ product code). 1,347 entries on 12 Nov 2026 (1a 883, 1b 134, 1c 273, 1d 43, 1w 14; Dev probe 43311426786).
- And these declared checks hold: unique, not_null(catalog), accepted_values(catalog), not_null(benefit_code), not_null(benefit_name), not_null(raw_sha256)

Evidence: warehouse/models/silver/nfz_services/nfz_services_benefits.sql, warehouse/models/silver/nfz_services/_nfz_services.yml, ingestion/sources/nfz_services.yaml

## SI-168 silver.nfz_waiting_times_monthly `observed`
- Given the newest accepted Bronze data of nfz_waiting_times
- When Silver is built
- Then `silver.nfz_waiting_times_monthly` holds: Counts of the NFZ waiting-times snapshots (register PLS-015) by voivodeship ('00' = Poland), case and month, zohelo calculations on unchanged published values: waiting_lists (queue entries listed, snapshot month), persons_awaiting (sum of the published month-end counts for the month before the snapshot, each waiting list once: the entries of a list shown at several places, many_places Y, enter once when they all give the same count and not at all when they differ; missing counts are not summed), lists_reporting (lists whose count was summed). Grain: measure_code x province_code x case_code x period_month.
- And these declared checks hold: unique, not_null(measure_code), accepted_values(measure_code), not_null(unit_code), accepted_values(unit_code), not_null(province_code), not_null(case_code), not_null(period_month), not_null(value), not_null(raw_sha256)
- And test `nfz_waiting_times_bronze_in_silver` passes: NFZ waiting times (PLS-015): every Bronze entity of a complete month (all 32 entities of 2 cases x 16 voivodeships in Bronze) yields its waiting_lists row in silver.nfz_waiting_times_monthly. A month with fewer entities is left out of Silver on purpose (macro poc_nfz_waiting_times_snapshots) and is …
- And test `nfz_waiting_times_monthly_complete` passes: NFZ waiting times (PLS-015) monthly counts: every snapshot month has the queue entries of Poland ('00') and the 16 voivodeships for both cases, and Poland is the sum of the voivodeships for every measure and month.

Evidence: warehouse/models/silver/nfz_waiting_times/nfz_waiting_times_monthly.sql, warehouse/models/silver/nfz_waiting_times/_nfz_waiting_times.yml, ingestion/sources/nfz_waiting_times.yaml

## SI-169 silver.nfz_waiting_times_providers `observed`
- Given the newest accepted Bronze data of nfz_waiting_times
- When Silver is built
- Then `silver.nfz_waiting_times_providers` holds: Healthcare providers listing queues in the newest complete NFZ waiting-times snapshot (register PLS-015): one row per NFZ voivodeship branch and provider code with counts of queue entries and places (no name, REGON, NIP, registry number or seat: one-person practices are named after the practitioner). Grain: province_code x provider_code.
- And these declared checks hold: unique, not_null(province_code), not_null(provider_code), not_null(snapshot_month)
- And test `nfz_waiting_times_providers_complete` passes: NFZ waiting times (PLS-015) providers: every NFZ voivodeship branch lists providers, and every provider has a queue entry.

Evidence: warehouse/models/silver/nfz_waiting_times/nfz_waiting_times_providers.sql, warehouse/models/silver/nfz_waiting_times/_nfz_waiting_times.yml, ingestion/sources/nfz_waiting_times.yaml

## SI-170 silver.nfz_waiting_times_queues `observed`
- Given the newest accepted Bronze data of nfz_waiting_times
- When Silver is built
- Then `silver.nfz_waiting_times_queues` holds: NFZ waiting times, API Terminy Leczenia v1.4 (register PLS-015; licence nfz_itl_api_terms, the regulations on the v1.4 statute page): every queue entry (provider x place x benefit x case 1 stable / 2 urgent) of the newest complete monthly snapshot, values as published (persons awaiting, removed and average waiting period of the statistics month; the forecast time to the benefit as published text with its as-at date). No history is offered by the API: snapshots begin with the first scheduled run. Grain: queue_id. Trial run: see ingestion/sources/nfz_waiting_times.yaml.
- And these declared checks hold: unique, not_null(queue_id), not_null(snapshot_month), not_null(province_code), accepted_values(province_code), not_null(case_code), accepted_values(case_code), not_null(benefit), not_null(provider_code), accepted_values(many_places), accepted_values(type_building), not_null(raw_sha256)
- And test `nfz_waiting_times_bronze_in_silver` passes: NFZ waiting times (PLS-015): every Bronze entity of a complete month (all 32 entities of 2 cases x 16 voivodeships in Bronze) yields its waiting_lists row in silver.nfz_waiting_times_monthly. A month with fewer entities is left out of Silver on purpose (macro poc_nfz_waiting_times_snapshots) and is …
- And test `nfz_waiting_times_complete` passes: NFZ waiting times (PLS-015), newest complete snapshot: every case x voivodeship has queues, and the places confirm the mapping of poc_geography__nfz_waiting_times (NFZ code n = TERYT code 2n): in every NFZ voivodeship the most common TERYT voivodeship of the places is 2n, and places in another …

Evidence: warehouse/models/silver/nfz_waiting_times/nfz_waiting_times_queues.sql, warehouse/models/silver/nfz_waiting_times/_nfz_waiting_times.yml, ingestion/sources/nfz_waiting_times.yaml

## SI-171 silver.nid_monuments_decisions `observed`
- Given the newest accepted Bronze data of nid_monuments
- When Silver is built
- Then `silver.nid_monuments_decisions` holds: The register decisions of each item of silver.nid_monuments_items that has one (own, "jw." or as a part of an ensemble): register number, decision date (null when the list prints no full date; the printed text kept) and register_key = list:number:date, one register entry. Grain: list_code × item_number × decision_number. tests/nid_monuments_decisions_complete.sql checks the share of numbered items whose decision dates could not be read.
- And these declared checks hold: unique, not_null(list_code), not_null(item_number), not_null(decision_number), not_null(register_key), not_null(register_role), accepted_values(register_role), not_null(raw_sha256)
- And test `nid_monuments_decisions_complete` passes: nid_monuments (register PLS-026): in every list, at most 10 % of the numbered items have no decision with a full date (a register number printed without " z <dd.mm.yyyy>", a year or a two-digit year only, a typo).

Evidence: warehouse/models/silver/nid_monuments/nid_monuments_decisions.sql, warehouse/models/silver/nid_monuments/_nid_monuments.yml, ingestion/sources/nid_monuments.yaml

## SI-172 silver.nid_monuments_items `observed`
- Given the newest accepted Bronze data of nid_monuments
- When Silver is built
- Then `silver.nid_monuments_items` holds: NID register of immovable monuments, register book A (licence unresolved, internal), from bronze.nid_monuments_items: every item of the newest copy of the 17 PDF lists (16 voivodeships, Warsaw separate), with the object, the register part as printed, its register_role (numbered, same_as_above, component, unnumbered; rules in the model header), the powiat as printed in the page header, the locality and the date of the list. No street address. Grain: list_code × item_number. Counts per list and role in the PR's Dev trial; tests/nid_monuments_items_complete.sql checks every list is present.
- And these declared checks hold: unique, not_null(list_code), accepted_values(list_code), not_null(woj_code), accepted_values(woj_code), not_null(item_number), not_null(powiat_text), not_null(list_state_date), not_null(register_role), accepted_values(register_role), not_null(raw_sha256)
- And test `nid_monuments_items_complete` passes: nid_monuments (register PLS-026): every one of the 17 register lists is in Silver with at least 1,000 items (the smallest list, podlaskie, had 2,424 on 30.06.2026, Dev probe 43799285327). A list whose page layout stops matching the decoder is rejected in Bronze and shows up here instead of thinning …

Evidence: warehouse/models/silver/nid_monuments/nid_monuments_items.sql, warehouse/models/silver/nid_monuments/_nid_monuments.yml, ingestion/sources/nid_monuments.yaml

## SI-173 silver.oecd_cli `observed`
- Given the newest accepted Bronze data of oecd
- When Silver is built
- Then `silver.oecd_cli` holds: OECD composite leading indicators and confidence indicators (SDMX dataflow OECD.SDD.STES:DSD_STES@DF_CLI) from bronze.oecd_observations: newest version of the cli selection, every area the OECD publishes (members, partners, OECD, G7, G20, EA20, EU and other aggregates), monthly and quarterly. Grain: series_key × time_period. obs_value in index points (UNIT_MEASURE IX) or growth rates (TRANSFORMATION GY). Poland: business and consumer confidence (BCICP from 1997-07, CCICP from 2001-05). The amplitude-adjusted CLI (LI) covers 22 areas only (G20 economies, G7, G20, A5M, G4E, NAFTA), not Poland, EU, EA20 or OECD (Dev trial 42777288678, 10 Nov 2026).
- And these declared checks hold: unique, not_null(ref_area), not_null(freq), accepted_values(freq), not_null(measure), not_null(time_period), not_null(raw_sha256)

Evidence: warehouse/models/silver/oecd/oecd_cli.sql, warehouse/models/silver/oecd/_oecd.yml, ingestion/sources/oecd.yaml

## SI-174 silver.openalex_institution_works_by_year `observed`
- Given the newest accepted Bronze data of openalex
- When Silver is built
- Then `silver.openalex_institution_works_by_year` holds: Works and open-access works per year of each institution OpenAlex places in Poland (counts_by_year: the recent years OpenAlex lists; a year not listed has no row; citations per year are not kept, 0 in years OpenAlex does not cover). Not additive over institutions. Grain: institution_id x year.
- And these declared checks hold: unique, not_null(institution_id), not_null(year), not_null(works_count), not_null(oa_works_count), not_null(raw_sha256)
- And test `openalex_institution_works_by_year_complete` passes: openalex: counts_by_year of the 200 largest Polish institutions held every year 2010-2026 (Dev probe 45816100460). Fewer than 200 institutions with years, a year outside the twenty years before the read, open-access works above all works, or a negative count fails here.

Evidence: warehouse/models/silver/openalex/openalex_institution_works_by_year.sql, warehouse/models/silver/openalex/_openalex.yml, ingestion/sources/openalex.yaml

## SI-175 silver.openalex_institutions_pl `observed`
- Given the newest accepted Bronze data of openalex
- When Silver is built
- Then `silver.openalex_institutions_pl` holds: The institutions OpenAlex places in Poland (register CD-028): OpenAlex id, URI, ROR as published, name, type, city and region text, coordinates, all-time works and citation counts at the read, parent ids, updated date. Organisations only. Grain: institution_id.
- And these declared checks hold: not_null(institution_id), unique(institution_id), not_null(display_name), not_null(institution_type), accepted_values(institution_type), not_null(country_code), accepted_values(country_code), not_null(raw_sha256)
- And test `openalex_institutions_pl_complete` passes: openalex: OpenAlex placed 1,352 institutions in Poland on 26 Nov 2026 (Dev probe 45816100460). A list cut short (fewer than 1,200), an id that is not an OpenAlex institution id, or an institution whose parents name itself fails here. One test per Silver model (it reads only this model).

Evidence: warehouse/models/silver/openalex/openalex_institutions_pl.sql, warehouse/models/silver/openalex/_openalex.yml, ingestion/sources/openalex.yaml

## SI-176 silver.openalex_works_pl_counts `observed`
- Given the newest accepted Bronze data of openalex
- When Silver is built
- Then `silver.openalex_works_pl_counts` holds: OpenAlex REST API (register CD-028; licence cc0_openalex): works with at least one authorship affiliated with an institution in Poland (filter institutions.country_code:PL, each work once), by publication year, as published: selection all, open_access, or field (primary topic's OpenAlex field, field_id with field and domain names). Every publication year OpenAlex holds; the year of the copy is still filling. Grain: selection x field_id x publication_year (field_id '_T' outside selection field). History 1812-2027 (Dev trial 45825975173: 175 years, 1,818,049 works; 1,290 works of meta.count have no publication year and no group).
- And these declared checks hold: unique, not_null(selection), accepted_values(selection), not_null(field_id), accepted_values(field_id), accepted_values(domain_id), not_null(publication_year), not_null(works), not_null(raw_sha256)
- And test `openalex_works_pl_counts_complete` passes: openalex: the works_pl copy held 175 publication years for all works and 26 fields (Dev probe 45813299261, 26 Nov 2026). A copy cut short (fewer than 150 years, a field without rows, no year as late as the year before the read), or counts that contradict each other (open access or the sum of the …

Evidence: warehouse/models/silver/openalex/openalex_works_pl_counts.sql, warehouse/models/silver/openalex/_openalex.yml, ingestion/sources/openalex.yaml

## SI-177 silver.opendata_locations `observed`
- Given the newest accepted Bronze data of opendata_org
- When Silver is built
- Then `silver.opendata_locations` holds: OpenData.org locations of organizations (LOCATION records), address, coordinates, company BQ id.

Evidence: warehouse/entity/opendata_locations.sql, warehouse/models/bronze/sources.yml, ingestion/sources/opendata_org.yaml

## SI-178 silver.opendata_organizations `observed`
- Given the newest accepted Bronze data of opendata_org
- When Silver is built
- Then `silver.opendata_organizations` holds: OpenData.org organizations (BrightQuery COMPANY records), name, address, coordinates, BQ id, Placekey.

Evidence: warehouse/entity/opendata_organizations.sql, warehouse/models/bronze/sources.yml, ingestion/sources/opendata_org.yaml

## SI-179 silver.opendata_people `observed`
- Given the newest accepted Bronze data of opendata_org
- When Silver is built
- Then `silver.opendata_people` holds: OpenData.org people linked to businesses (PEOPLE_BUSINESS records), name, role, company BQ id. Personal data.

Evidence: warehouse/entity/opendata_people.sql, warehouse/models/bronze/sources.yml, ingestion/sources/opendata_org.yaml

## SI-180 silver.osm_poland_tag_counts `observed`
- Given the newest accepted Bronze data of osm_poland
- When Silver is built
- Then `silver.osm_poland_tag_counts` holds: OpenStreetMap Poland (register CD-027, route O49: the owner's GitHub release osm-poland-YYYY-MM of the 16 Geofabrik voivodeship extracts). Number of OSM objects per voivodeship, extract date, kind (node, way, relation), tag key of a closed list of 18 keys and value as tagged. Grain: voivodeship x extract_date x kind x tag_key x tag_value. History: one snapshot per release, from the extracts of 29 Nov 2026 (Dev trial 46457861279). © OpenStreetMap contributors, ODbL 1.0 (share-alike). Completeness: tests/osm_poland_entities_in_silver.sql.
- And these declared checks hold: unique, not_null(voivodeship), accepted_values(voivodeship), not_null(terc), not_null(extract_date), not_null(kind), accepted_values(kind), not_null(tag_key), accepted_values(tag_key), not_null(tag_value), not_null(objects), not_null(raw_sha256)
- And test `osm_poland_entities_in_silver` passes: osm_poland: every voivodeship x extract date in Bronze (every landed release) yields Silver rows, and every extract date in Silver holds all 16 voivodeships; returns what is missing. A Silver filter that drops a copy, or a release landed in part, would otherwise thin the counts silently.

Evidence: warehouse/models/silver/osm_poland/osm_poland_tag_counts.sql, warehouse/models/silver/osm_poland/_osm_poland.yml, ingestion/sources/osm_poland.yaml

## SI-181 silver.otomoto_series `observed`
- Given the newest accepted Bronze data of otomoto
- When Silver is built
- Then `silver.otomoto_series` holds: OTOMOTO Insights, Raport Rynkowy OTOMOTO (register CD-034; licence unresolved, internal): the series of the monthly report chosen for Gold, Poland, by segment (the report's tabs Samochody używane, Samochody nowe, Motocykle, Maszyny ciężkie): active_listings (average daily active listings on OTOMOTO), users_index and buyers_index (monthly users and buyers, January 2025 = 100). The newest edition that holds a month is kept; value as published (text that is not a number keeps value null, value_status not_numeric, never 0). Grain: measure_code x segment_label x period_month. History 2025-01 to 2026-08 from the August 2026 edition (Dev trial 45821781004: 180 rows).
- And these declared checks hold: unique, not_null(measure_code), accepted_values(measure_code), not_null(segment_label), accepted_values(segment_label), not_null(period_month), not_null(value_status), accepted_values(value_status), not_null(unit_code), accepted_values(unit_code), not_null(edition), not_null(raw_sha256)
- And test `otomoto_series_complete` passes: otomoto: the newest edition held has the month it is named after for active listings in all four segments, for users in the three segments with a traffic chart and for buyers in two (Dev probe 45814610880, August 2026); every series has every month between its first and last (an edition repeats the …

Evidence: warehouse/models/silver/otomoto/otomoto_series.sql, warehouse/models/silver/otomoto/_otomoto.yml, ingestion/sources/otomoto.yaml

## SI-182 silver.owid_charts `observed`
- Given the newest accepted Bronze data of owid
- When Silver is built
- Then `silver.owid_charts` holds: Our World in Data chart metadata from bronze.owid_charts (register CD-031): one row per selected chart and column of its metadata.json, with the chart's citation (its attribution), the column's unit, lastUpdated (the source's version), nextUpdate and indicator id as published. Grain: chart × short_name.
- And these declared checks hold: unique, not_null(chart), accepted_values(chart), not_null(short_name), not_null(raw_sha256)
- And test `owid_charts_declared` passes: Our World in Data (CD-031): the metadata.json of every chart of poc_owid_charts describes its value column with the unit the Gold measure declares (published_unit) and a lastUpdated date, so a chart whose unit or version field changes upstream fails here instead of reaching Gold under the old unit.

Evidence: warehouse/models/silver/owid/owid_charts.sql, warehouse/models/silver/owid/_owid.yml, ingestion/sources/owid.yaml

## SI-183 silver.owid_observations `observed`
- Given the newest accepted Bronze data of owid
- When Silver is built
- Then `silver.owid_observations` holds: Our World in Data chart values from bronze.owid_values (register CD-031): the three selected charts, consumption-based CO2 emissions per capita (Global Carbon Budget, tonnes per person), electoral democracy index (V-Dem, 0 to 1) and GDP per capita (Maddison Project Database, international-$ in 2011 prices), every OWID entity (countries by ISO alpha-3, OWID's own areas, regions and income groups without a code, historical states), every year the chart has. Grain: chart × entity_name × year. Values as published; empty cells are no rows. Whole series are revised in place (newest copy only).
- And these declared checks hold: unique, not_null(chart), accepted_values(chart), not_null(entity_name), not_null(year), not_null(indicator), accepted_values(indicator), not_null(value), not_null(raw_sha256)
- And test `owid_observations_charts` passes: Our World in Data (CD-031): every chart of poc_owid_charts (the Gold blocks) has values in Silver, and no year lies in or after the current one (the charts publish observations, not projections; the Global Carbon Budget projects its release year).

Evidence: warehouse/models/silver/owid/owid_observations.sql, warehouse/models/silver/owid/_owid.yml, ingestion/sources/owid.yaml

## SI-184 silver.pig_boreholes_boreholes `observed`
- Given the newest accepted Bronze data of pig_boreholes
- When Silver is built
- Then `silver.pig_boreholes_boreholes` holds: PIG-PIB Central Geological Database (CBDG), subsystem boreholes (register PL-ENV-014; CC BY 4.0 via dane.gov.pl dataset 677, open-conditional): one row per borehole of the newest WFS download of the layer Otwory_wiertnicze_CBDG. Grain: id_cbdg (CBDG borehole id); objectid is unique too. Depth, stratigraphy, drilling purpose and year, elevation, coordinates, location basis, locality and the gmina, powiat and voivodeship names, archive, inventory number, core store, geophysics, analyses and studies as published (Polish, with the English labels the WFS gives), the point in degrees (EPSG:4326); snapshot_date = download date: the register state on that date. Completeness: tests/pig_boreholes_boreholes_complete.sql. History: drilling years 1824-2026 (Dev trial 45899934080).
- And these declared checks hold: unique, unique, not_null(id_cbdg), not_null(objectid), accepted_values(drilling_purpose), accepted_values(voivodeship_name), not_null(geophysics), accepted_values(geophysics), not_null(analyses), accepted_values(analyses), not_null(point_lon), not_null(point_lat), not_null(snapshot_date), not_null(raw_sha256)
- And test `pig_boreholes_boreholes_complete` passes: PIG-PIB CBDG boreholes (silver.pig_boreholes_boreholes): the layer is present and not cut short. The WFS answered 336,758 features on 26 Nov 2026 (resultType=hits, Dev trial 45899934080: 336,758 Silver rows); Landing checks every download against its hits count, so fewer than the minimum below …

Evidence: warehouse/models/silver/pig_boreholes/pig_boreholes_boreholes.sql, warehouse/models/silver/pig_boreholes/_pig_boreholes.yml, ingestion/sources/pig_boreholes.yaml

## SI-185 silver.pig_midas_deposits `observed`
- Given the newest accepted Bronze data of pig_midas
- When Silver is built
- Then `silver.pig_midas_deposits` holds: PIG-PIB MIDAS (register PL-ENV-015; PIG-PIB rules for re-use of public sector information, open-conditional): mineral deposit contours of the newest WFS download, documented deposits (layer deposits) and deposits removed from the balance (layer deposits_removed, archival selection). Grain: layer x objectid; deposit_number is the MIDAS deposit number, repeated on the contours of one deposit (fields, minerals). Mineral, document, location method, GIS area, centroid and point on the surface (EPSG:4326 degrees), snapshot_date = download date. Completeness: tests/pig_midas_deposits_complete.sql. Trial run in the PR.
- And these declared checks hold: unique, not_null(layer), accepted_values(layer), not_null(objectid), not_null(deposit_number), not_null(mineral_code), not_null(mineral), not_null(point_lon), not_null(point_lat), not_null(snapshot_date), not_null(raw_sha256)
- And test `pig_midas_deposits_complete` passes: PIG-PIB MIDAS (silver.pig_midas_deposits): both layers are present and neither is cut short. The WFS answered 18,186 documented and 4,002 removed contours on 26 Nov 2026 (Dev probe 45818533713, resultType=hits the same); a layer with fewer than the minimum below (a truncated response that still …

Evidence: warehouse/models/silver/pig_midas/pig_midas_deposits.sql, warehouse/models/silver/pig_midas/_pig_midas.yml, ingestion/sources/pig_midas.yaml

## SI-186 silver.pig_midas_mining_areas `observed`
- Given the newest accepted Bronze data of pig_midas
- When Silver is built
- Then `silver.pig_midas_mining_areas` holds: PIG-PIB MIDAS (register PL-ENV-015): mining area contours (obszary górnicze) of the newest WFS download, current (layer mining_areas, status aktualny) and abolished (layer mining_areas_archival, status zniesiony, archival selection). Grain: layer x contour_id (ID_konturu). Register number, legal dates, decisions, legal area in m2 (Powierzchnia OG) and GIS area, deposit and mineral, centroid and point on the surface. Completeness: tests/pig_midas_mining_areas_complete.sql. Trial run in the PR.
- And these declared checks hold: unique, not_null(layer), accepted_values(layer), not_null(contour_id), accepted_values(status), not_null(point_lon), not_null(point_lat), not_null(snapshot_date), not_null(raw_sha256)
- And test `pig_midas_mining_areas_complete` passes: PIG-PIB MIDAS (silver.pig_midas_mining_areas): both layers are present and neither is cut short. The WFS answered 6,176 current and 5,062 archival contours on 26 Nov 2026 (Dev probe 45818533713, resultType=hits the same); a layer with fewer than the minimum below (a truncated response that still …

Evidence: warehouse/models/silver/pig_midas/pig_midas_mining_areas.sql, warehouse/models/silver/pig_midas/_pig_midas.yml, ingestion/sources/pig_midas.yaml

## SI-187 silver.pig_midas_mining_terrains `observed`
- Given the newest accepted Bronze data of pig_midas
- When Silver is built
- Then `silver.pig_midas_mining_terrains` holds: PIG-PIB MIDAS (register PL-ENV-015): mining terrain contours (tereny górnicze) of the newest WFS download, current (layer mining_terrains, status aktualny) and abolished (layer mining_terrains_archival, status zniesiony, archival selection). Grain: layer x contour_id (ID_konturu). Same columns as pig_midas_mining_areas. Completeness: tests/pig_midas_mining_terrains_complete.sql. Trial run in the PR.
- And these declared checks hold: unique, not_null(layer), accepted_values(layer), not_null(contour_id), accepted_values(status), not_null(point_lon), not_null(point_lat), not_null(snapshot_date), not_null(raw_sha256)
- And test `pig_midas_mining_terrains_complete` passes: PIG-PIB MIDAS (silver.pig_midas_mining_terrains): both layers are present and neither is cut short. The WFS answered 6,001 current and 4,800 archival contours on 26 Nov 2026 (Dev probe 45818533713, resultType=hits the same); a layer with fewer than the minimum below (a truncated response that still …

Evidence: warehouse/models/silver/pig_midas/pig_midas_mining_terrains.sql, warehouse/models/silver/pig_midas/_pig_midas.yml, ingestion/sources/pig_midas.yaml

## SI-188 silver.pkw_results `observed`
- Given the newest accepted Bronze data of pkw
- When Silver is built
- Then `silver.pkw_results` holds: PKW election results (register PLG-029): every value cell of the area-level result files (voivodeship, powiat, gmina; sejmiki also Poland by town and country) of Sejm 2023, European Parliament 2024, voivodeship assemblies 2024 and President 2025 (rounds 1 and 2), newest copy of each declared file. Grain: entity x source_row x column_number (one published cell); semantic key election_key x area_level x file_kind x area_key x column_label x breakdown_code x settlement_code. Values as published (counts and per cent), TERYT codes as published padded to 6 digits and cut to the level; abroad, ships and code-less rows kept with area_kind. is_ambiguous marks the cells whose semantic key repeats (two committees of one name in the sejmiki town/country file, 12 cells on 26 Nov 2026); they are kept here and left out of Gold. Trial run: see ingestion/sources/pkw.yaml.
- And these declared checks hold: unique, unique, not_null(election_key), accepted_values(election_key), not_null(election_type), accepted_values(election_type), not_null(election_date), not_null(area_level), accepted_values(area_level), not_null(file_kind), accepted_values(file_kind), not_null(area_kind), accepted_values(area_kind), not_null(area_key) and 9 more
- And test `pkw_results_complete` passes: PKW election results (models/silver/pkw/pkw_results.sql): every declared file must be in Silver with its areas (16 voivodeships; 380 powiats; at least 2,400 gminas, the files differ in how cities with powiat rights and Warsaw's districts are listed; Poland once in the sejmiki town/country file), …

Evidence: warehouse/models/silver/pkw/pkw_results.sql, warehouse/models/silver/pkw/_pkw.yml, ingestion/sources/pkw.yaml

## SI-189 silver.policja_statistics_offences `observed`
- Given the newest accepted Bronze data of policja_statistics
- When Silver is built
- Then `silver.policja_statistics_offences` holds: Polish Police statistics portal (register PLG-033): offences recorded, offences detected and the detection rate (% detected) per offence category workbook (ogolem = all offences, wybrane_7 = seven selected categories), area as printed (Polska, the 16 voivodeships, the two police areas inside Mazowieckie) and year, from 1999. Grain: category_code x area_name x measure_code x period_year. Columns found by header text; 'n.d.' and empty cells kept with a null value and their cell_status. Aggregates only, no data about persons. History and trial run: see ingestion/sources/policja_statistics.yaml.
- And these declared checks hold: unique, not_null(category_code), accepted_values(category_code), not_null(area_name), not_null(measure_code), accepted_values(measure_code), not_null(unit_code), accepted_values(unit_code), not_null(period_year), not_null(cell_status), accepted_values(cell_status), not_null(raw_sha256)
- And test `policja_statistics_offences_complete` passes: policja_statistics: every category workbook (ogolem, wybrane_7) is present; every year between its first and last year is present; every category x year x measure has Poland and all 16 voivodeships ("woj.

Evidence: warehouse/models/silver/policja_statistics/policja_statistics_offences.sql, warehouse/models/silver/policja_statistics/_policja_statistics.yml, ingestion/sources/policja_statistics.yaml

## SI-190 silver.prg_address_points `observed`
- Given the newest accepted Bronze data of gugik_prg
- When Silver is built
- Then `silver.prg_address_points` holds: Address points of the newest national address package (register PL-ENV-007, #3106; entity punkty_adresowe, layer PRG_PunktyAdresowe_POLSKA), one row per point, one file replaced whole per package (entity table, ingestion/to_bronze/gugik_prg/entities.py): the 11 attributes as text (OGC_FID, ID_IIP, NUMER_PORZ, KOD_POCZT, DATA_NAD, NAZWA_ULC, ID_ULIC, NAZWA_GMI, TERYT_GMI, NAZWA_MSC, ID_SIMC), x and y as printed (EPSG:2180), the geometry type, the layer's .prj text and provenance. The package's other layers are not loaded.
- And test `gugik_prg_address_points_complete` passes: GUGiK PRG address points (silver.prg_address_points, written per package by the loader, #3106): the table holds one package, between 7 and 11 million points (8,647,096 in the package of 26 Nov 2026, Dev probe 45811745316), with points in all 16 voivodeships and in at least 2,400 gmina codes (about …

Evidence: warehouse/entity/prg_address_points.sql, warehouse/models/bronze/gugik_prg.yml, ingestion/sources/gugik_prg.yaml

## SI-191 silver.prg_units `observed`
- Given the newest accepted Bronze data of gugik_prg
- When Silver is built
- Then `silver.prg_units` holds: PRG units of the newest national package: layer, level, TERYT code (JPT_KOD_JE), name, area in hectares (JPT_POWIER), validity dates, geometry as WKB (geographic ETRS89 as published). One row per boundary feature, a unit of one layer, in the newest package.
- And these declared checks hold: unique, not_null(layer), not_null(unit_level)

Evidence: warehouse/models/silver/gugik_prg/prg_units.sql, warehouse/models/silver/gugik_prg/_gugik_prg.yml, ingestion/sources/gugik_prg.yaml

## SI-192 silver.prng_object_gminas `observed`
- Given the newest accepted Bronze data of gugik_prng
- When Silver is built
- Then `silver.prng_object_gminas` holds: GUGiK PRNG (register PL-ENV-002): the gminas of the published points of each named object of silver.prng_objects (its main point, or the start and end points of a linear object), as the register lists them. Grain: prng_id × gmina_code; point_roles lists the points in that gmina ('main', 'start', 'end'). Powiat and voivodeship codes are the first 4 and 2 digits of the TERYT gmina code.
- And these declared checks hold: unique, not_null(prng_id), not_null(gmina_code), not_null(point_roles), not_null(entity), not_null(raw_sha256)
- And test `gugik_prng_object_gminas_complete` passes: GUGiK PRNG (silver.prng_object_gminas): the localities cover the gminas of Poland (2,477 gminas; the package of 12 Nov 2026 named 2,479 distinct gmina codes for its localities) and every voivodeship. Fewer than 2,400 gmina codes or 16 voivodeship codes means the territory columns were not read.

Evidence: warehouse/models/silver/gugik_prng/prng_object_gminas.sql, warehouse/models/silver/gugik_prng/_gugik_prng.yml, ingestion/sources/gugik_prng.yaml

## SI-193 silver.prng_objects `observed`
- Given the newest accepted Bronze data of gugik_prng
- When Silver is built
- Then `silver.prng_objects` holds: GUGiK PRNG, state register of geographical names (register PL-ENV-002; "Dane są dostępne bezpłatnie i do dowolnego wykorzystania", geoportal.gov.pl), national part, newest copy of each package: one row per named object, localities (entity miejscowosci) and physiographic objects (entity obiekty_fizjograficzne). Grain: prng_id. Names, status, category and kind, territory and coordinates as published; latitude and longitude parsed from the WGS84 text of a single main point. Profile and trial run in the PR.
- And these declared checks hold: not_null(prng_id), unique(prng_id), not_null(entity), accepted_values(entity), not_null(iip_id), unique(iip_id), not_null(name), not_null(name_status), accepted_values(name_status), not_null(object_category), accepted_values(object_category), not_null(object_kind), not_null(representation_kind), accepted_values(representation_kind) and 2 more
- And test `gugik_prng_objects_complete` passes: GUGiK PRNG (silver.prng_objects): both parts of the national register are present and neither is cut short. The packages of 12 Nov 2026 held 124,236 localities and 131,525 physiographic objects; a part with fewer than 100,000 objects (a truncated or wrong file that still passed the Bronze layout …

Evidence: warehouse/models/silver/gugik_prng/prng_objects.sql, warehouse/models/silver/gugik_prng/_gugik_prng.yml, ingestion/sources/gugik_prng.yaml

## SI-194 silver.pse_reports_his_wlk_cal `observed`
- Given the newest accepted Bronze data of pse_reports
- When Silver is built
- Then `silver.pse_reports_his_wlk_cal` holds: PSE Reports API v2, report his-wlk-cal (register PL-ENV-019): basic quantities of the national power system after the day in MW per 15-minute period (demand, wind wi, photovoltaics pv and the generating-unit groups and exchange balances under PSE's codes), business days from 2024-06-14 to the newest landed day, from the newest copy of each day's file. Grain: business_date x dtime_utc. Fields PSE does not publish for a day are null, never 0.
- And these declared checks hold: unique, not_null(entity), not_null(business_date), not_null(dtime_utc), not_null(dtime), not_null(dtime_local), not_null(utc_offset_hours), accepted_values(utc_offset_hours), not_null(periods_expected), accepted_values(periods_expected), not_null(source_version), not_null(raw_sha256)
- And test `pse_reports_his_wlk_cal_complete` passes: pse_reports his-wlk-cal: every business day from 2024-06-14 (the API's first day) to the newest day in Silver is there, from one file (entity his_wlk_cal_<YYYYMMDD> of that day), with every 15-minute period of the local day (96; 92 or 100 on DST days) at distinct UTC times.

Evidence: warehouse/models/silver/pse_reports/pse_reports_his_wlk_cal.sql, warehouse/models/silver/pse_reports/_pse_reports.yml, ingestion/sources/pse_reports.yaml

## SI-195 silver.pse_reports_rce_pln `observed`
- Given the newest accepted Bronze data of pse_reports
- When Silver is built
- Then `silver.pse_reports_rce_pln` holds: PSE Reports API v2, report rce-pln (register PL-ENV-019): market energy price RCE in PLN/MWh per 15-minute period, business days from 2024-06-14 (the API's first day) to the newest landed day, from the newest copy of each day's file. Grain: business_date x dtime_utc. dtime_utc is the UTC end of the period, dtime the published local end (text: the repeated autumn DST hour is marked '02a:15'), dtime_local the local end as a timestamp; periods_expected is 96 (92 or 100 on DST days). Dev trial: see ingestion/sources/pse_reports.yaml.
- And these declared checks hold: unique, not_null(entity), not_null(business_date), not_null(dtime_utc), not_null(dtime), not_null(dtime_local), not_null(utc_offset_hours), accepted_values(utc_offset_hours), not_null(periods_expected), accepted_values(periods_expected), not_null(rce_pln), not_null(source_version), not_null(raw_sha256)
- And test `pse_reports_rce_pln_complete` passes: pse_reports rce-pln: every business day from 2024-06-14 (the API's first day) to the newest day in Silver is there, from one file (entity rce_pln_<YYYYMMDD> of that day), with every 15-minute period of the local day (96; 92 or 100 on DST days) at distinct UTC times.

Evidence: warehouse/models/silver/pse_reports/pse_reports_rce_pln.sql, warehouse/models/silver/pse_reports/_pse_reports.yml, ingestion/sources/pse_reports.yaml

## SI-196 silver.public_debt `observed`
- Given the newest accepted Bronze data of mf_public_debt
- When Silver is built
- Then `silver.public_debt` holds: Ministry of Finance public debt workbook (newest copy) in long form: one row per sheet × block × item × period end (quarter ends; the EDP and GDP sheets from 2001-12-31). Sheets: public finance sector debt before and after consolidation by subsector, by instrument (place of issue; residency), general government (EDP) debt by ESA 2010 instrument (item_code AF.x), the PDP–EDP bridge, and debt in relation to GDP. unit mln_pln (nominal, million zloty) or ratio (fraction of GDP). Non-numeric cells (b.d., -) are left out.
- And these declared checks hold: unique, not_null(sheet_name), not_null(item_label), not_null(period_end), not_null(value), not_null(unit), accepted_values(unit), not_null(raw_sha256)

Evidence: warehouse/models/silver/mf_public_debt/public_debt.sql, warehouse/models/silver/mf_public_debt/_mf_public_debt.yml, ingestion/sources/mf_public_debt.yaml

## SI-197 silver.pzh_epimeld_cases `observed`
- Given the newest accepted Bronze data of pzh_epimeld
- When Silver is built
- Then `silver.pzh_epimeld_cases` holds: Registered cases of infectious diseases and poisonings and incidence per 100,000 population (live births for the congenital diseases, children for the tables of children under 2 and aged 0-14), per year, disease (the bulletin's disease line, name and ICD-10 codes) and area (Poland 'PL', voivodeships by TERYT code), from the per-disease voivodeship tables of NIZP PZH-PIB's annual bulletins "Choroby zakaźne i zatrucia w Polsce" (register PLS-019; bronze.pzh_epimeld_rows). Grain: period_year x disease_key x area_code. Each value from the newest bulletin that prints it (Poland's year Y from bulletin Y+1 when it exists; voivodeships from bulletin Y). Rows whose cases are printed "-" (no case) are not loaded. History and counts: Dev trial (PR body).
- And these declared checks hold: unique, not_null(period_year), not_null(period_date), not_null(disease_key), not_null(disease_label), not_null(area_code), accepted_values(area_code), not_null(cases), not_null(incidence_header), accepted_values(incidence_header), not_null(incidence_unit_code), accepted_values(incidence_unit_code), not_null(incidence_dropped), not_null(preliminary) and 2 more
- And test `pzh_epimeld_cases_complete` passes: pzh_epimeld_cases: every year from the first to the last has Poland rows, and in each bulletin's own year the voivodeships of a disease add up to the POLSKA row of the same block (voivodeships without a case are not printed; blocks with a row Bronze could not read, or with a printed row whose …

Evidence: warehouse/models/silver/pzh_epimeld/pzh_epimeld_cases.sql, warehouse/models/silver/pzh_epimeld/_pzh_epimeld.yml, ingestion/sources/pzh_epimeld.yaml

## SI-198 silver.radon_courses `observed`
- Given the newest accepted Bronze data of radon
- When Silver is built
- Then `silver.radon_courses` holds: RAD-on / POL-on study programmes (API resource courses; register PLS-023, OPI PIB; terms not established: internal only), newest Landing copy. Grain: course_uuid (POL-on's own id), every status. Level, profile, ISCED field and status as published; launches (form, title, start) and disciplines kept as JSON. History: current state only (snapshot); trial run in ingestion/sources/radon.yaml.
- And these declared checks hold: not_null(course_uuid), unique(course_uuid), not_null(level_code), accepted_values(level_code), not_null(profile_code), accepted_values(profile_code), not_null(status_code), accepted_values(status_code), not_null(main_institution_kind_code), accepted_values(main_institution_kind_code), not_null(main_institution_uuid), not_null(raw_sha256)
- And test `radon_courses_complete` passes: radon (RAD-on / POL-on, #2990): the newest study-programme copy is the whole register: at least 8,000 programmes (11,696 on 12 Nov 2026), leading institutions in all 16 voivodeships, and no programme without level or status.

Evidence: warehouse/models/silver/radon/radon_courses.sql, warehouse/models/silver/radon/_radon.yml, ingestion/sources/radon.yaml

## SI-199 silver.radon_institutions `observed`
- Given the newest accepted Bronze data of radon
- When Silver is built
- Then `silver.radon_institutions` holds: RAD-on / POL-on institutions of the higher education and science system (register PLS-023, OPI PIB; terms not established: internal only), newest Landing copy. Grain: institution_uuid (POL-on's own id), every kind and status. Non-person fields only (the head of the institution and contact details are dropped before Landing). History: current state only (snapshot); trial run in ingestion/sources/radon.yaml.
- And these declared checks hold: not_null(institution_uuid), unique(institution_uuid), not_null(name), not_null(kind_code), accepted_values(kind_code), not_null(status_code), accepted_values(status_code), not_null(status_name), accepted_values(status_name), not_null(raw_sha256)
- And test `radon_institutions_complete` passes: radon (RAD-on / POL-on, #2990): the newest institutions copy is the whole register, not a cut-off answer: at least 500 institutions (840 on 12 Nov 2026) and operating institutions in all 16 voivodeships.

Evidence: warehouse/models/silver/radon/radon_institutions.sql, warehouse/models/silver/radon/_radon.yml, ingestion/sources/radon.yaml

## SI-200 silver.releases `observed`
- Given the newest accepted Bronze data of release_calendars
- When Silver is built
- Then `silver.releases` holds: Announced releases of official statistics for the topics layer (O32): Eurostat euro indicators, GUS kalendarium (Publikacje GUS), ECB statistical calendar and Governing Council meetings; newest copy of each calendar file; kpi_keys links a release to v2 KPIs (seed release_kpi, Eurostat dataset codes). NBP and the Ministry of Finance are parked (bot protection, refused connections); the seed release_calendar.csv stays the manual fallback. One row per announced release (release_id).
- And these declared checks hold: not_null(release_id), unique(release_id), not_null(publisher), accepted_values(publisher), not_null(release_date), not_null(title), not_null(raw_sha256)

Evidence: warehouse/models/silver/release_calendars/releases.sql, warehouse/models/silver/release_calendars/_release_calendars.yml, ingestion/sources/release_calendars.yaml

## SI-201 silver.rpwdl_cells `observed`
- Given the newest accepted Bronze data of rpwdl
- When Silver is built
- Then `silver.rpwdl_cells` holds: Organisational cells (komórki organizacyjne) of the units with bed and place counts, newest active and inactive files of each snapshot year. Grain: snapshot_year x cell_id.
- And these declared checks hold: unique, not_null(cell_id), not_null(snapshot_year), not_null(unit_id), not_null(ledger_state), accepted_values(ledger_state), not_null(raw_sha256)
- And test `rpwdl_cells_complete` passes: rpwdl_cells (register PLS-020): both ledger files (active, inactive) are present and active rows cover 16 voivodeships (voivodeship_code comes from silver.teryt_terc, so no code list is typed here). A register file that stops loading or a TERYT column that changes meaning fails here instead of …

Evidence: warehouse/models/silver/rpwdl/rpwdl_cells.sql, warehouse/models/silver/rpwdl/_rpwdl.yml, ingestion/sources/rpwdl.yaml

## SI-202 silver.rpwdl_establishments `observed`
- Given the newest accepted Bronze data of rpwdl
- When Silver is built
- Then `silver.rpwdl_establishments` holds: Establishments (zakłady lecznicze) of the healthcare providers, newest active and inactive files of each snapshot year. Grain: snapshot_year x establishment_id.
- And these declared checks hold: unique, not_null(establishment_id), not_null(snapshot_year), not_null(ledger_state), accepted_values(ledger_state), not_null(raw_sha256)
- And test `rpwdl_establishments_complete` passes: rpwdl_establishments (register PLS-020): both ledger files (active, inactive) are present and active rows cover 16 voivodeships (voivodeship_code comes from silver.teryt_terc, so no code list is typed here).

Evidence: warehouse/models/silver/rpwdl/rpwdl_establishments.sql, warehouse/models/silver/rpwdl/_rpwdl.yml, ingestion/sources/rpwdl.yaml

## SI-203 silver.rpwdl_practices `observed`
- Given the newest accepted Bronze data of rpwdl
- When Silver is built
- Then `silver.rpwdl_practices` holds: Professional practices of the 8 practice registers (individual and group practices of physicians, nurses and midwives, physiotherapists, laboratory diagnosticians), newest active and inactive files, without any identifier (an individual practice is one practitioner). Grain: entity x source_row_number (the file row; the entity carries the snapshot year).
- And these declared checks hold: unique, not_null(entity), not_null(snapshot_year), not_null(source_row_number), not_null(practice_register), accepted_values(practice_register), not_null(ledger_state), accepted_values(ledger_state), not_null(raw_sha256)
- And test `rpwdl_practices_complete` passes: rpwdl_practices (register PLS-020): both ledger files (active, inactive) are present and active rows cover 16 voivodeships (voivodeship_code comes from silver.teryt_terc, so no code list is typed here).

Evidence: warehouse/models/silver/rpwdl/rpwdl_practices.sql, warehouse/models/silver/rpwdl/_rpwdl.yml, ingestion/sources/rpwdl.yaml

## SI-204 silver.rpwdl_providers `observed`
- Given the newest accepted Bronze data of rpwdl
- When Silver is built
- Then `silver.rpwdl_providers` holds: Healthcare providers (podmioty wykonujące działalność leczniczą), one row per provider ledger of the newest active and inactive files, without any identifier (a provider can be one natural person). Grain: entity x source_row_number (the file row; the entity carries the snapshot year).
- And these declared checks hold: unique, accepted_values, not_null(entity), not_null(snapshot_year), not_null(source_row_number), not_null(ledger_state), accepted_values(ledger_state), accepted_values(authority_type), not_null(is_active), not_null(raw_sha256)
- And test `rpwdl_providers_complete` passes: rpwdl_providers (register PLS-020): both ledger files (active, inactive) are present and active rows cover 16 voivodeships (voivodeship_code comes from silver.teryt_terc, so no code list is typed here).

Evidence: warehouse/models/silver/rpwdl/rpwdl_providers.sql, warehouse/models/silver/rpwdl/_rpwdl.yml, ingestion/sources/rpwdl.yaml

## SI-205 silver.rpwdl_units `observed`
- Given the newest accepted Bronze data of rpwdl
- When Silver is built
- Then `silver.rpwdl_units` holds: Organisational units (jednostki organizacyjne) of the establishments, newest active and inactive files. Grain: snapshot_year x unit_id (newest files of each snapshot year).
- And these declared checks hold: unique, not_null(unit_id), not_null(snapshot_year), not_null(establishment_id), not_null(ledger_state), accepted_values(ledger_state), not_null(raw_sha256)
- And test `rpwdl_units_complete` passes: rpwdl_units (register PLS-020): both ledger files (active, inactive) are present and active rows cover 16 voivodeships (voivodeship_code comes from silver.teryt_terc, so no code list is typed here). A register file that stops loading or a TERYT column that changes meaning fails here instead of …

Evidence: warehouse/models/silver/rpwdl/rpwdl_units.sql, warehouse/models/silver/rpwdl/_rpwdl.yml, ingestion/sources/rpwdl.yaml

## SI-206 silver.rspo_institutions `observed`
- Given the newest accepted Bronze data of rspo
- When Silver is built
- Then `silver.rspo_institutions` holds: Register entries of RSPO (schools, institutions, complexes, branches) per school year, state of 30 September, 2020/2021 to 2025/2026: type, unit kind, public status, pupil category, governing-body type, TERYT codes, pupils, classes and teachers as published. Grain: rspo_number x school_year.
- And these declared checks hold: unique, not_null(school_year), not_null(rspo_number), not_null(voivodeship_teryt), accepted_values(voivodeship_teryt), not_null(powiat_teryt), not_null(gmina_teryt), not_null(gmina_type), accepted_values(gmina_type), not_null(is_school), not_null(institution_type_id), accepted_values(institution_type_id), accepted_values(parent_type_id), not_null(unit_kind_id) and 15 more
- And test `rspo_institutions_complete` passes: RSPO register entries (models/silver/rspo/rspo_institutions.sql): every school year from 2020/2021 to the newest list is present with at least 50,000 entries in all 16 voivodeships (each list 2020-2025 holds 55,500 to 55,750), and every gmina code lies in its powiat and every powiat in its …

Evidence: warehouse/models/silver/rspo/rspo_institutions.sql, warehouse/models/silver/rspo/_rspo.yml, ingestion/sources/rspo.yaml

## SI-207 silver.sdds_calendar_releases `observed`
- Given the newest accepted Bronze data of sdds_calendar
- When Silver is built
- Then `silver.sdds_calendar_releases` holds: SDDS advance release calendar of Poland (registers TP-012 NBP, TP-013 Ministry of Finance), from bronze.sdds_calendar_cells: one row per expected release in the newest copy of each calendar year's workbook. Grain: entity x category x reference_period x release_date. Table (sector sheet), data category, publisher (nbp, mf or gus, by category), last update of the category row, the month column, release date, reference period as published with its frequency (M, Q), start and end, and check_status for the slips of the file (kept, never corrected). The 2026 workbook (Dev trial, see the PR) runs from 2025-03-31 (a slip) to 2027-02-22. Completeness: tests/sdds_calendar_releases_complete.sql.
- And these declared checks hold: unique, not_null(entity), not_null(calendar_year), not_null(sector), accepted_values(sector), not_null(category), not_null(publisher), accepted_values(publisher), not_null(column_month), not_null(release_date), not_null(reference_period), not_null(period_frequency), accepted_values(period_frequency), not_null(period_start) and 3 more
- And test `sdds_calendar_releases_complete` passes: sdds_calendar (TP-012, TP-013): every calendar workbook in Silver is one copy of one calendar year and lists releases of both entries built from it, NBP and the Ministry of Finance, and of each of their dated categories of the 2026 workbook; Silver is not empty.

Evidence: warehouse/models/silver/sdds_calendar/sdds_calendar_releases.sql, warehouse/models/silver/sdds_calendar/_sdds_calendar.yml, ingestion/sources/sdds_calendar.yaml

## SI-208 silver.sejm_mps `observed`
- Given the newest accepted Bronze data of sejm
- When Silver is built
- Then `silver.sejm_mps` holds: Sejm API (register PLG-024), term 10: one row per MP, allowlisted fields only (no names or other personal data). Grain: term x mp_id. Club code, constituency number and name, voivodeship, active flag as published.
- And these declared checks hold: unique, not_null(term), accepted_values(term), not_null(mp_id), not_null(is_active), not_null(district_num), not_null(raw_sha256)
- And test `sejm_mps_complete` passes: sejm (PLG-024): the Sejm has 460 seats, so between 440 and 460 MPs of term 10 are active (a seat stays empty only until the next candidate takes the oath); fewer or more means a cut-off or changed list. One test per Silver model (it reads no other model).

Evidence: warehouse/models/silver/sejm/sejm_mps.sql, warehouse/models/silver/sejm/_sejm.yml, ingestion/sources/sejm.yaml

## SI-209 silver.sejm_prints `observed`
- Given the newest accepted Bronze data of sejm
- When Silver is built
- Then `silver.sejm_prints` holds: Sejm API (register PLG-024), terms 9 and 10: one row per print (druk). Grain: term x print_number. Title and dates as published; prints_listed = the number of prints /sejm/term lists for the term.
- And these declared checks hold: unique, not_null(term), accepted_values(term), not_null(print_number), not_null(title), not_null(raw_sha256)
- And test `sejm_prints_complete` passes: sejm (PLG-024): the prints of each term match the count /sejm/term lists (up to 3 apart for the current term, whose lists are read some seconds apart while prints are added), and every print belongs to its answer's term. One test per Silver model (it reads no other model).

Evidence: warehouse/models/silver/sejm/sejm_prints.sql, warehouse/models/silver/sejm/_sejm.yml, ingestion/sources/sejm.yaml

## SI-210 silver.sejm_sitting_days `observed`
- Given the newest accepted Bronze data of sejm
- When Silver is built
- Then `silver.sejm_sitting_days` holds: Sejm API (register PLG-024), terms 9 and 10: one row per day of a numbered sitting. Grain: term x sitting_number x day_date. Days as the proceedings list gives them (days after the build date have is_held false); votings_listed = votings the API lists for the day (empty on a day without votes); per sitting, the votings and days with votes the voting days list gives and the votings rows loaded in Bronze (for the completeness test). History and trial run: ingestion/sources/sejm.yaml.
- And these declared checks hold: unique, not_null(term), accepted_values(term), not_null(sitting_number), not_null(day_date), not_null(is_held), not_null(raw_sha256)
- And test `sejm_sitting_days_complete` passes: sejm (PLG-024): every term's sittings are numbered 1..n without a gap (a sitting the proceedings list lost, or a term not landed, fails here); every day the voting days list gives for a sitting is one of its days with its count (votings_listed), and is held; and every sitting's votings rows in …

Evidence: warehouse/models/silver/sejm/sejm_sitting_days.sql, warehouse/models/silver/sejm/_sejm.yml, ingestion/sources/sejm.yaml

## SI-211 silver.sejm_votings `observed`
- Given the newest accepted Bronze data of sejm
- When Silver is built
- Then `silver.sejm_votings` holds: Sejm API (register PLG-024), terms 9 and 10: one row per voting. Grain: term x sitting_number x voting_number. Time, kind, majority, title, topic, description and totals as published; yes, no and abstain are empty for list votes (ON_LIST, per-option result not loaded) and traditional votes (TRADITIONAL), for which the API sends 0; for traditional votes total_voted, present, not_participating and against_all sent as 0 (not counted) are empty as well; present and total_voted of 0 are empty for every kind (list votes send present 0), while list votes keep their real totals voted. Individual MPs' votes are not read.
- And these declared checks hold: unique, not_null(term), accepted_values(term), not_null(sitting_number), not_null(voting_number), not_null(voted_at), not_null(kind), accepted_values(kind), not_null(majority_type), accepted_values(majority_type), not_null(raw_sha256)
- And test `sejm_votings_complete` passes: sejm (PLG-024): the number of votings of every sitting with votings rows equals the number the API's voting days list gives for the sitting (rows the decoder dropped fail here; a sitting of that list without any votings row, whose answer was not landed or loaded, fails sejm_sitting_days_complete), …

Evidence: warehouse/models/silver/sejm/sejm_votings.sql, warehouse/models/silver/sejm/_sejm.yml, ingestion/sources/sejm.yaml

## SI-212 silver.senat_clubs `observed`
- Given the newest accepted Bronze data of senat
- When Silver is built
- Then `silver.senat_clubs` holds: Senate of the Republic of Poland (register PLG-025, route O50): club or circle of each term XI senator as the clubs list shows it. Grain: senator_id. Club name and printed member count as published. Public-role data (O50).
- And these declared checks hold: not_null(senator_id), unique(senator_id), not_null(club_number), not_null(club_name), not_null(member_count), not_null(raw_sha256)
- And test `senat_clubs_complete` passes: senat (PLG-025): the newest Bronze copy of the clubs list yields Silver rows; every club's rows equal the count it prints; every senator in office on the senators list is in a club or circle block (a missing one shows the layout or the list changed). One test per Silver model.

Evidence: warehouse/models/silver/senat/senat_clubs.sql, warehouse/models/silver/senat/_senat.yml, ingestion/sources/senat.yaml

## SI-213 silver.senat_senator_votes `observed`
- Given the newest accepted Bronze data of senat
- When Silver is built
- Then `silver.senat_senator_votes` holds: Senate of the Republic of Poland (register PLG-025, route O50): each senator's mark in each vote of term XI as printed on the vote's print page. Grain: vote_id x row_number. senator_id only when the words of the printed name match exactly one senator on the senators list; name and mark as printed, a blank cell empty (vote 14870 prints one). Public-role data (O50).
- And these declared checks hold: unique, not_null(vote_id), not_null(row_number), accepted_values(mark), not_null(raw_sha256)
- And test `senat_senator_votes_complete` passes: senat (PLG-025): every landed vote print page yields one Silver row per senator row it prints (senators_listed), and the senators marked 'za' equal the printed 'za' total. One test per Silver model.

Evidence: warehouse/models/silver/senat/senat_senator_votes.sql, warehouse/models/silver/senat/_senat.yml, ingestion/sources/senat.yaml

## SI-214 silver.senat_senators `observed`
- Given the newest accepted Bronze data of senat
- When Silver is built
- Then `silver.senat_senators` holds: Senate of the Republic of Poland (register PLG-025, route O50): one row per senator of term XI on the senators list. Grain: senator_id. Name as printed and, for a mandate that ended, its date; no photos, biographies or reasons.
- And these declared checks hold: not_null(senator_id), unique(senator_id), not_null(term), accepted_values(term), not_null(name), not_null(raw_sha256)
- And test `senat_clubs_complete` passes: senat (PLG-025): the newest Bronze copy of the clubs list yields Silver rows; every club's rows equal the count it prints; every senator in office on the senators list is in a club or circle block (a missing one shows the layout or the list changed). One test per Silver model.
- And test `senat_senators_complete` passes: senat (PLG-025): the Senate has 100 seats; the senators list shows between 90 and 100 senators in office (a seat can be vacant until a by-election) and a date for every mandate that ended. One test per Silver model.

Evidence: warehouse/models/silver/senat/senat_senators.sql, warehouse/models/silver/senat/_senat.yml, ingestion/sources/senat.yaml

## SI-215 silver.senat_sitting_days `observed`
- Given the newest accepted Bronze data of senat
- When Silver is built
- Then `silver.senat_sitting_days` holds: Senate of the Republic of Poland (register PLG-025, route O50), term XI: one row per sitting day. Grain: sitting_id x day_number. Days of finished and running sittings as the sittings list shows them, day_date read from the printed dates (never guessed: an unread date fails the tests), status as printed, whether the day's votes page is landed and how many votes it lists. History and trial run: ingestion/sources/senat.yaml.
- And these declared checks hold: unique, not_null(sitting_id), not_null(sitting_number), not_null(day_number), not_null(day_date), not_null(status_text), accepted_values(status_text), not_null(raw_sha256)
- And test `senat_sitting_days_complete` passes: senat (PLG-025): every sitting of term XI from 1 to the newest finished one has its days, and within a sitting the days follow each other in date order: a list page that was not read, a sitting dropped by the parser or a date read in the wrong order fails here.

Evidence: warehouse/models/silver/senat/senat_sitting_days.sql, warehouse/models/silver/senat/_senat.yml, ingestion/sources/senat.yaml

## SI-216 silver.senat_votes `observed`
- Given the newest accepted Bronze data of senat
- When Silver is built
- Then `silver.senat_votes` holds: Senate of the Republic of Poland (register PLG-025, route O50), term XI: one row per vote. Grain: vote_id (also unique: sitting_id x vote_number). Subject and subtitle as printed on the sitting day's votes page, the day's date, the totals printed on the vote's page (empty while that page is not read, results_landed false).
- And these declared checks hold: unique, unique, not_null(vote_id), not_null(sitting_id), not_null(day_number), not_null(day_date), not_null(vote_number), not_null(subject), not_null(raw_sha256)
- And test `senat_senator_votes_complete` passes: senat (PLG-025): every landed vote print page yields one Silver row per senator row it prints (senators_listed), and the senators marked 'za' equal the printed 'za' total. One test per Silver model.
- And test `senat_votes_complete` passes: senat (PLG-025): the votes of every sitting are numbered 1..n without a gap (a day page not read or a vote row the parser dropped fails here), and a vote whose page is read has every total, with for + against + abstained = voted. One test per Silver model (it reads no other model).

Evidence: warehouse/models/silver/senat/senat_votes.sql, warehouse/models/silver/senat/_senat.yml, ingestion/sources/senat.yaml

## SI-217 silver.sw_statistics_monthly `observed`
- Given the newest accepted Bronze data of sw_statistics
- When Silver is built
- Then `silver.sw_statistics_monthly` holds: Prison Service monthly statistics (register PLG-032, sw.gov.pl), Poland, monthly from September 2020, from the newest copy of each monthly workbook (a correction replaces its month): persons held on the last day of the month by category (pre-trial, convicted, punished) and of which women (table 1), by prison-service district (table 2), and capacity, persons held and occupancy rate in % (table 4). Grain: entity x table_code x measure_code x breakdown_code x sex_code. Values as published, found by sheet title, row label and column header (header comment of the model); a dash has no value. Trial run: see ingestion/sources/sw_statistics.yaml.
- And these declared checks hold: unique, not_null(period_month), not_null(stock_date), not_null(entity), not_null(table_code), accepted_values(table_code), not_null(measure_code), accepted_values(measure_code), not_null(breakdown_code), accepted_values(breakdown_code), not_null(sex_code), accepted_values(sex_code), not_null(unit_code), accepted_values(unit_code) and 3 more
- And test `sw_statistics_monthly_complete` passes: sw_statistics: every monthly workbook gives table 1 whole (4 categories x total and women = 8 rows), the core rows of table 4 (registered and actual capacity and persons held, residential occupancy), and a table 2 whose total equals table 1's total and whose districts add up to its total in every …
- And test `sw_statistics_months_in_silver` passes: sw_statistics: every report month in Bronze (bronze.sw_statistics_cells, entity = YYYY-MM) yields Silver rows. A workbook the Silver model no longer reads (a renamed sheet title, an entity in another shape) would otherwise drop its month silently; returns the month missing.

Evidence: warehouse/models/silver/sw_statistics/sw_statistics_monthly.sql, warehouse/models/silver/sw_statistics/_sw_statistics.yml, ingestion/sources/sw_statistics.yaml

## SI-218 silver.ted_notices `observed`
- Given the newest accepted Bronze data of ted_notices
- When Silver is built
- Then `silver.ted_notices` holds: TED notices of Polish buyers (register PLG-023, TED Search API v3 of the Publications Office of the EU; licence unresolved, internal): every notice published from 2025-01-01 whose buyer country is Poland. Grain: publication_number (one row per published notice; a change or correction is its own notice). Notice and form type, procedure type, contract nature, CPV codes, buyer countries (ISO alpha-3), buyer NUTS codes and buyer legal types as published (no buyer names: not requested); estimated value of the procedure with its currency as published. tests/ted_notices_pages_complete.sql checks that no page of a publication day is missing and that the day's notices equal the total the answer states. History and trial run: see ingestion/sources/ted_notices.yaml.
- And these declared checks hold: not_null(publication_number), unique(publication_number), not_null(publication_year), not_null(notice_type), accepted_values(notice_type), not_null(form_type), accepted_values(form_type), accepted_values(procedure_type), not_null(publication_date), not_null(buyer_countries), not_null(day_total_notices), not_null(entity), not_null(raw_sha256)
- And test `ted_notices_pages_complete` passes: ted_notices: every publication day in Silver has all its pages (1 to the last), every page but the last is full (250 notices, the page size of ingestion/to_landing/ted_notices/), and the day's notices equal the total its answers state (day_total_notices, every page of the day the same).

Evidence: warehouse/models/silver/ted_notices/ted_notices.sql, warehouse/models/silver/ted_notices/_ted_notices.yml, ingestion/sources/ted_notices.yaml

## SI-219 silver.teryt_simc `observed`
- Given the newest accepted Bronze data of gus_teryt
- When Silver is built
- Then `silver.teryt_simc` holds: TERYT SIMC (official) — localities at the newest catalogue state with gmina TERC code and parent locality. One row per locality (simc_code).
- And these declared checks hold: not_null(simc_code), unique(simc_code), not_null(gmina_terc_code), relationships(gmina_terc_code), not_null(has_common_name), not_null(source_version)

Evidence: warehouse/models/silver/gus_teryt/teryt_simc.sql, warehouse/models/silver/gus_teryt/_gus_teryt.yml, ingestion/sources/gus_teryt.yaml

## SI-220 silver.teryt_terc `observed`
- Given the newest accepted Bronze data of gus_teryt
- When Silver is built
- Then `silver.teryt_terc` holds: TERYT TERC (official) — voivodeships, powiats and gminas at the newest catalogue state; terc_code = WOJ[POW[GMI RODZ]]. One row per territorial unit (terc_code).
- And these declared checks hold: not_null(terc_code), unique(terc_code), accepted_values(unit_level)

Evidence: warehouse/models/silver/gus_teryt/teryt_terc.sql, warehouse/models/silver/gus_teryt/_gus_teryt.yml, ingestion/sources/gus_teryt.yaml

## SI-221 silver.topic_attention `observed`
- Given the newest accepted Bronze data of wikimedia_pageviews
- When Silver is built
- Then `silver.topic_attention` holds: Public attention per topic and day (topics layer, O32): Wikipedia user views (all access) summed over the topic's articles in seed topic_signal (wiki_article rows, pl and en), from bronze.wiki_pageviews; the newest landed value per article and day wins. One row per topic and day.
- And these declared checks hold: unique, not_null(topic_key), relationships(topic_key), not_null(day), not_null(views), not_null(raw_sha256)

Evidence: warehouse/models/silver/topics/topic_attention.sql, warehouse/models/silver/topics/_topics.yml, ingestion/sources/wikimedia_pageviews.yaml

## SI-222 silver.topic_volume `observed`
- Given the newest accepted Bronze data of gdelt
- When Silver is built
- Then `silver.topic_volume` holds: News volume and tone per topic and day (topics layer, O32) from bronze.gdelt_timeline (GDELT DOC 2.0 API timelines of the topic's query in seed topic_signal): matching articles, all monitored articles, their ratio (volume_share, the heat score's volume signal) and average tone; newest landed value per day. One row per topic and day.
- And these declared checks hold: unique, not_null(topic_key), relationships(topic_key), not_null(day), not_null(raw_sha256)

Evidence: warehouse/models/silver/topics/topic_volume.sql, warehouse/models/silver/topics/_topics.yml, ingestion/sources/gdelt.yaml

## SI-223 silver.treasury_debt `observed`
- Given the newest accepted Bronze data of mf_treasury_debt
- When Silver is built
- Then `silver.treasury_debt` holds: Ministry of Finance State Treasury debt workbook (newest copy) in long form: one row per sheet × block × item × period end (month ends since 2001). Sheets: debt by instrument, by holder, by currency, actual maturity, duration and average maturity, maturity of Treasury securities. Repeated labels are told apart by item_occurrence. unit mln_pln, ratio ('%'-formatted cells) or number (duration sheet, years).
- And these declared checks hold: unique, not_null(sheet_name), not_null(item_label), not_null(period_end), not_null(value), not_null(unit), accepted_values(unit), not_null(raw_sha256)

Evidence: warehouse/models/silver/mf_treasury_debt/treasury_debt.sql, warehouse/models/silver/mf_treasury_debt/_mf_treasury_debt.yml, ingestion/sources/mf_treasury_debt.yaml

## SI-224 silver.ulc_airports_airports `observed`
- Given the newest accepted Bronze data of ulc_airports
- When Silver is built
- Then `silver.ulc_airports_airports` holds: The airports of the ULC quarterly tables (register PL-ENV-026) as an entity table. Grain: airport_code (ICAO). ICAO and IATA codes and the TERYT voivodeship from the correspondence of this build (macro poc_ulc_airports_list; the tables print names only); the names as printed and the first and last quarter from ulc_airports_traffic.
- And these declared checks hold: unique(airport_code), not_null(airport_code), not_null(terc_woj_code)

Evidence: warehouse/models/silver/ulc_airports/ulc_airports_airports.sql, warehouse/models/silver/ulc_airports/_ulc_airports.yml, ingestion/sources/ulc_airports.yaml

## SI-225 silver.ulc_airports_traffic `observed`
- Given the newest accepted Bronze data of ulc_airports
- When Silver is built
- Then `silver.ulc_airports_traffic` holds: Passengers handled and passenger flight operations (take-offs and landings) in regular and charter traffic per Polish airport and in total ('_T', the tables' "Suma"), per quarter, from the quarter tables of ULC's quarterly PDFs "statystyki wg portów lotniczych" (register PL-ENV-026; bronze.ulc_airports_rows). Grain: period_date x airport_code x measure_code. Each value from the newest file that prints its quarter (files print the quarter and the same quarter of the two previous years); transit passengers and general aviation are not included (note under every table). History Q1 2008 - Q1 2026 (Q1 2010 - Q1 2026 files). Dev trial 43831892099: 2,228 rows, 73 quarters.
- And these declared checks hold: unique, not_null(period_date), not_null(period_quarter), accepted_values(period_quarter), not_null(airport_code), accepted_values(airport_code), not_null(airport_label), not_null(measure_code), accepted_values(measure_code), not_null(value), not_null(value_variants), accepted_values(value_variants), not_null(unit_code), accepted_values(unit_code) and 2 more
- And test `ulc_airports_traffic_complete` passes: ulc_airports_traffic: every quarter from the first to the last has the total row ('_T') of both measures, and the airports of a quarter add up to its total (each table is checked against its "Suma" row; all rows of a quarter come from the same newest file).

Evidence: warehouse/models/silver/ulc_airports/ulc_airports_traffic.sql, warehouse/models/silver/ulc_airports/_ulc_airports.yml, ingestion/sources/ulc_airports.yaml

## SI-226 silver.un_sdg_observations `observed`
- Given the newest accepted Bronze data of un_sdg
- When Silver is built
- Then `silver.un_sdg_observations` holds: UN Global SDG Indicators Database (register GL-018; licence unresolved, internal): every series record of Poland and the other 26 EU countries in the newest release (bulk CSV of the database archive), one row per ObservationID with the indicators it is listed under, values as published (value null with value_kind 'no_value' for NaN and 'below' for censored values such as '<2.5', never 0), units, nature, observation status and the disaggregation dimensions as published. Grain: series_code x geo_area_code x time_period x dimensions. Release 2026.Q3.G.01 (Dev trial 45939006900): 442,595 rows, 618 series, 1970-2026.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(observation_id), unique(observation_id), not_null(series_code), not_null(geo_area_code), not_null(time_period), not_null(dimensions), not_null(unit_code), not_null(release_name), not_null(value_kind), accepted_values(value_kind), not_null(nature) and 5 more
- And test `un_sdg_observations_complete` passes: un_sdg: the newest release holds every one of the 27 EU countries with at least 5,000 rows, at least 500 series with a value, Poland (616) with at least 300 series with a value and its under-five mortality (SH_DYN_MORT, both sexes) for every year from 2000 to its last year, and one release only …

Evidence: warehouse/models/silver/un_sdg/un_sdg_observations.sql, warehouse/models/silver/un_sdg/_un_sdg.yml, ingestion/sources/un_sdg.yaml

## SI-227 silver.un_wpp_demographic_indicators `observed`
- Given the newest accepted Bronze data of un_wpp
- When Silver is built
- Then `silver.un_wpp_demographic_indicators` holds: UN World Population Prospects 2024, demographic indicators, medium variant, from bronze.un_wpp_rows: 555 locations (countries and areas, regions, income and ad-hoc groups incl. European Union (EU: 27), LocID 1551) × years 1950-2101; estimates to 2023, projections from 2024 (is_projection). Grain: loc_id × year. Populations in thousands.
- And these declared checks hold: unique, not_null(loc_id), not_null(location), not_null(year), not_null(variant), accepted_values(variant), not_null(raw_sha256)

Evidence: warehouse/models/silver/un_wpp/un_wpp_demographic_indicators.sql, warehouse/models/silver/un_wpp/_un_wpp.yml, ingestion/sources/un_wpp.yaml

## SI-228 silver.un_wpp_population_age_groups `observed`
- Given the newest accepted Bronze data of un_wpp
- When Silver is built
- Then `silver.un_wpp_population_age_groups` holds: UN World Population Prospects 2024, population on 1 July by broad age group (0-14, 15-64, 65+; thousands) and dependency ratios per 100 aged 15-64, summed from the 21 five-year groups of the medium variant; 555 locations × 1950-2100. Grain: loc_id × year.
- And these declared checks hold: unique, not_null(loc_id), not_null(year), not_null(age_groups), accepted_values(age_groups), not_null(pop_total), not_null(pop_0_14), not_null(pop_15_64), not_null(pop_65_plus), not_null(raw_sha256)

Evidence: warehouse/models/silver/un_wpp/un_wpp_population_age_groups.sql, warehouse/models/silver/un_wpp/_un_wpp.yml, ingestion/sources/un_wpp.yaml

## SI-229 silver.unctad_commodity_prices `observed`
- Given the newest accepted Bronze data of unctad
- When Silver is built
- Then `silver.unctad_commodity_prices` holds: UNCTAD Data Hub table US_CommodityPrice_M from bronze.unctad_rows (newest copy): free market commodity prices and indices, monthly from 1995 (period 1995M01; no economy), 19,961 rows (Dev probes 43084525257, 43084992517). Generic shape of macros/unctad.sql: period, economy (UNCTAD M49-based code and label), other dimensions and the measures (value, footnote, missing-value reason) as JSON maps by name. One row per month and combination of dimension members.
- And these declared checks hold: unique, not_null(period), not_null(measure_values), not_null(raw_sha256)

Evidence: warehouse/models/silver/unctad/unctad_commodity_prices.sql, warehouse/models/silver/unctad/_unctad.yml, ingestion/sources/unctad.yaml

## SI-230 silver.unctad_digital_services_trade `observed`
- Given the newest accepted Bronze data of unctad
- When Silver is built
- Then `silver.unctad_digital_services_trade` holds: UNCTAD Data Hub table US_DigitallyDeliverableServices from bronze.unctad_rows (newest copy): digitally deliverable services trade by category, annual from 2010, 122,752 rows (Dev probes 43084525257, 43084992517). Generic shape of macros/unctad.sql: period, economy (UNCTAD M49-based code and label), other dimensions and the measures (value, footnote, missing-value reason) as JSON maps by name. One row per period, economy and combination of dimension members.
- And these declared checks hold: unique, not_null(period), not_null(measure_values), not_null(raw_sha256)

Evidence: warehouse/models/silver/unctad/unctad_digital_services_trade.sql, warehouse/models/silver/unctad/_unctad.yml, ingestion/sources/unctad.yaml

## SI-231 silver.unctad_fdi_flows_stock `observed`
- Given the newest accepted Bronze data of unctad
- When Silver is built
- Then `silver.unctad_fdi_flows_stock` holds: UNCTAD Data Hub table US_FdiFlowsStock from bronze.unctad_rows (newest copy): FDI inflows and outflows, inward and outward stocks (US$ million, % of world, GDP, GFCF), annual from 1990, 36,950 rows (Dev probes 43084525257, 43084992517). Generic shape of macros/unctad.sql: period, economy (UNCTAD M49-based code and label), other dimensions and the measures (value, footnote, missing-value reason) as JSON maps by name. One row per period, economy and combination of dimension members.
- And these declared checks hold: unique, accepted_values, accepted_values, not_null(period), not_null(measure_values), not_null(raw_sha256)
- And test `unctad_areas_present` passes: UNCTAD Gold build: every economy code of poc_unctad_areas (EU27 members, 3412 European Union (2020 …), 0000 World) is present in each of the three tables gold.build_unctad reads. A code the table spells differently (France 250 vs 251) would silently drop that area's series; returns the missing …

Evidence: warehouse/models/silver/unctad/unctad_fdi_flows_stock.sql, warehouse/models/silver/unctad/_unctad.yml, ingestion/sources/unctad.yaml

## SI-232 silver.unctad_liner_shipping_connectivity `observed`
- Given the newest accepted Bronze data of unctad
- When Silver is built
- Then `silver.unctad_liner_shipping_connectivity` holds: UNCTAD Data Hub table US_PLSCI from bronze.unctad_rows (newest copy): port liner shipping connectivity index (Q1 2023 = 100), quarterly from 2006 (dimension Port; no economy), 76,003 rows (Dev probes 43084525257, 43084992517). Generic shape of macros/unctad.sql: period, economy (UNCTAD M49-based code and label), other dimensions and the measures (value, footnote, missing-value reason) as JSON maps by name. One row per quarter and combination of dimension members.
- And these declared checks hold: unique, not_null(period), not_null(measure_values), not_null(raw_sha256)

Evidence: warehouse/models/silver/unctad/unctad_liner_shipping_connectivity.sql, warehouse/models/silver/unctad/_unctad.yml, ingestion/sources/unctad.yaml

## SI-233 silver.unctad_merchandise_trade `observed`
- Given the newest accepted Bronze data of unctad
- When Silver is built
- Then `silver.unctad_merchandise_trade` holds: UNCTAD Data Hub table US_TradeMerchTotal from bronze.unctad_rows (newest copy): merchandise exports and imports, total (US$ million, % of world, growth), annual from 1948, 46,108 rows (Dev probes 43084525257, 43084992517). Generic shape of macros/unctad.sql: period, economy (UNCTAD M49-based code and label), other dimensions and the measures (value, footnote, missing-value reason) as JSON maps by name. One row per period, economy and combination of dimension members.
- And these declared checks hold: unique, accepted_values, not_null(period), not_null(measure_values), not_null(raw_sha256)
- And test `unctad_areas_present` passes: UNCTAD Gold build: every economy code of poc_unctad_areas (EU27 members, 3412 European Union (2020 …), 0000 World) is present in each of the three tables gold.build_unctad reads. A code the table spells differently (France 250 vs 251) would silently drop that area's series; returns the missing …

Evidence: warehouse/models/silver/unctad/unctad_merchandise_trade.sql, warehouse/models/silver/unctad/_unctad.yml, ingestion/sources/unctad.yaml

## SI-234 silver.unctad_merchant_fleet `observed`
- Given the newest accepted Bronze data of unctad
- When Silver is built
- Then `silver.unctad_merchant_fleet` holds: UNCTAD Data Hub table US_MerchantFleet from bronze.unctad_rows (newest copy): merchant fleet by flag of registration and ship type (dwt, GT, ships), annual from 1980, 63,896 rows (Dev probes 43084525257, 43084992517). Generic shape of macros/unctad.sql: period, economy (UNCTAD M49-based code and label), other dimensions and the measures (value, footnote, missing-value reason) as JSON maps by name. One row per period, economy and combination of dimension members.
- And these declared checks hold: unique, not_null(period), not_null(measure_values), not_null(raw_sha256)

Evidence: warehouse/models/silver/unctad/unctad_merchant_fleet.sql, warehouse/models/silver/unctad/_unctad.yml, ingestion/sources/unctad.yaml

## SI-235 silver.unctad_port_calls `observed`
- Given the newest accepted Bronze data of unctad
- When Silver is built
- Then `silver.unctad_port_calls` holds: UNCTAD Data Hub table US_PortCalls from bronze.unctad_rows (newest copy): port calls and time in port by commercial market, annual 2018-2023, 1,197 rows (Dev probes 43084525257, 43084992517). Generic shape of macros/unctad.sql: period, economy (UNCTAD M49-based code and label), other dimensions and the measures (value, footnote, missing-value reason) as JSON maps by name. One row per period, economy and combination of dimension members.
- And these declared checks hold: unique, not_null(period), not_null(measure_values), not_null(raw_sha256)

Evidence: warehouse/models/silver/unctad/unctad_port_calls.sql, warehouse/models/silver/unctad/_unctad.yml, ingestion/sources/unctad.yaml

## SI-236 silver.unctad_seaborne_trade `observed`
- Given the newest accepted Bronze data of unctad
- When Silver is built
- Then `silver.unctad_seaborne_trade` holds: UNCTAD Data Hub table US_SeaborneTrade from bronze.unctad_rows (newest copy): seaborne trade loaded and discharged by cargo type (thousand tonnes), annual from 2000, 64,424 rows (Dev probes 43084525257, 43084992517). Generic shape of macros/unctad.sql: period, economy (UNCTAD M49-based code and label), other dimensions and the measures (value, footnote, missing-value reason) as JSON maps by name. One row per period, economy and combination of dimension members.
- And these declared checks hold: unique, not_null(period), not_null(measure_values), not_null(raw_sha256)

Evidence: warehouse/models/silver/unctad/unctad_seaborne_trade.sql, warehouse/models/silver/unctad/_unctad.yml, ingestion/sources/unctad.yaml

## SI-237 silver.unctad_services_trade `observed`
- Given the newest accepted Bronze data of unctad
- When Silver is built
- Then `silver.unctad_services_trade` holds: UNCTAD Data Hub table US_TradeServCatTotal from bronze.unctad_rows (newest copy): services exports and imports by EBOPS category (US$ million, shares, growth, % of GDP), annual from 2005, 807,733 rows (Dev probes 43084525257, 43084992517). Generic shape of macros/unctad.sql: period, economy (UNCTAD M49-based code and label), other dimensions and the measures (value, footnote, missing-value reason) as JSON maps by name. One row per period, economy and combination of dimension members.
- And these declared checks hold: unique, accepted_values, not_null(period), not_null(measure_values), not_null(raw_sha256)
- And test `unctad_areas_present` passes: UNCTAD Gold build: every economy code of poc_unctad_areas (EU27 members, 3412 European Union (2020 …), 0000 World) is present in each of the three tables gold.build_unctad reads. A code the table spells differently (France 250 vs 251) would silently drop that area's series; returns the missing …

Evidence: warehouse/models/silver/unctad/unctad_services_trade.sql, warehouse/models/silver/unctad/_unctad.yml, ingestion/sources/unctad.yaml

## SI-238 silver.undata_syb_values `observed`
- Given the newest accepted Bronze data of undata
- When Silver is built
- Then `silver.undata_syb_values` holds: UN Statistical Yearbook tables from bronze.undata_syb_values (UNdata, SYB68 edition, November 2025): newest copy of each of 27 tables (population, GDP, CPI, employment, labour force and unemployment, education, health, energy, CO2, balance of payments, internet use, migrants …), every country and M49 region. Grain: entity × area_code × year × series. Values typed (thousands separators removed); value_text keeps the published text (also for non-numeric entries).
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(area_code), not_null(year), not_null(series), not_null(raw_sha256)
- And test `undata_series_not_empty` passes: UNdata (#2861): gold.build_undata joins silver.undata_syb_values to macro poc_undata_series on the exact series text of the UN Statistical Yearbook (the Yearbook has no series codes). A new edition that rewords a series ("GDP real rates of growth (percent)") would empty the measure without any …

Evidence: warehouse/models/silver/undata/undata_syb_values.sql, warehouse/models/silver/undata/_undata.yml, ingestion/sources/undata.yaml

## SI-239 silver.undp_hdr_indices `observed`
- Given the newest accepted Bronze data of undp_hdr
- When Silver is built
- Then `silver.undp_hdr_indices` holds: UNDP Human Development Report composite indices from bronze.undp_hdr_values (Human Development Data Center, HDR25 complete time series, CC BY 3.0 IGO): newest report, every country and aggregate (ZZ… codes), indicators hdi, le, eys, mys, gnipc, gdi, gii, ihdi, phdi and components with sex variants, 1990 to the report's last year (HDR26: 2025). Grain: iso3 × indicator × year. A new report recalculates the whole series (compare within one release).
- And these declared checks hold: unique, not_null(iso3), not_null(indicator), accepted_values(indicator), not_null(year), not_null(raw_sha256)

Evidence: warehouse/models/silver/undp_hdr/undp_hdr_indices.sql, warehouse/models/silver/undp_hdr/_undp_hdr.yml, ingestion/sources/undp_hdr.yaml

## SI-240 silver.unece_observations `observed`
- Given the newest accepted Bronze data of unece
- When Silver is built
- Then `silver.unece_observations` holds: UNECE Statistical Database economic statistics (PXWeb folder 20-ME: macroeconomic overview, national accounts, labour force and wages, price indices, industrial production, external economic relations, globalization) from bronze.unece_observations and bronze.unece_codes: newest copy of each table, every UNECE member country and aggregate (E27 = EU-27, EAA = euro area). Grain: entity × series_key × time_period. Codes in dimensions_json, labels in labels_json.
- And these declared checks hold: unique, not_null(entity), not_null(table_id), not_null(series_key), not_null(time_period), not_null(raw_sha256)
- And test `unece_measures_match` passes: UNECE (#2861, #2885): gold.build_unece joins silver.unece_observations to macro poc_unece_measures on the exact PXWeb value codes of each built table. Returns the listed combinations that match no row in Silver (the UNECE renamed a code or a table: the measure would lose its rows) and the …

Evidence: warehouse/models/silver/unece/unece_observations.sql, warehouse/models/silver/unece/_unece.yml, ingestion/sources/unece.yaml

## SI-241 silver.unesco_uis_observations `observed`
- Given the newest accepted Bronze data of unesco_uis
- When Silver is built
- Then `silver.unesco_uis_observations` holds: UNESCO UIS indicators (CC BY-SA 4.0) from bronze.unesco_uis_observations: the newest copy of each Data API selection (entity) — gerd_gdp (EXPGDP.TOT, GERD as % of GDP) and tertiary_attainment (EA.5T8.AG25T99, .F, .M: completed short-cycle tertiary education or higher, population 25+, both sexes, female, male, %), every country and region and year the UIS publishes: GERD 1996-2024, attainment 1970-2025 (10,689 rows, Dev trial 43159213097). Grain: entity × indicator_id × geo_unit × year.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(indicator_id), accepted_values(indicator_id), not_null(geo_unit), not_null(year), not_null(raw_sha256)

Evidence: warehouse/models/silver/unesco_uis/unesco_uis_observations.sql, warehouse/models/silver/unesco_uis/_unesco_uis.yml, ingestion/sources/unesco_uis.yaml

## SI-242 silver.unhcr_population `observed`
- Given the newest accepted Bronze data of unhcr
- When Silver is built
- Then `silver.unhcr_population` holds: UNHCR Refugee Statistics (CC BY 4.0 with UNHCR's supplemental terms) from bronze.unhcr_population: forcibly displaced and stateless people (refugees, asylum seekers, returned refugees, IDPs of concern to UNHCR, returned IDPs, stateless, others of concern, other people in need of international protection, host community), end-of-year stocks in persons, for every country of asylum (entity population_by_asylum, origins summed) and for Poland by country of origin (entity poland_by_origin). Grain: entity × year × coa × coo. "-" is null, not 0. History and trial run in the PR.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(year), not_null(coa), not_null(coo), not_null(raw_sha256)
- And test `unhcr_selection` passes: UNHCR default-aggregation guard (register GL-029): the API sums every dimension left out of a request into one row ("-"). Each Silver entity must hold exactly its declared selection: population_by_asylum one row per country of asylum with origins summed (coo '-', coa never '-'), poland_by_origin …

Evidence: warehouse/models/silver/unhcr/unhcr_population.sql, warehouse/models/silver/unhcr/_unhcr.yml, ingestion/sources/unhcr.yaml

## SI-243 silver.uokik_decisions `observed`
- Given the newest accepted Bronze data of uokik_decisions
- When Silver is built
- Then `silver.uokik_decisions` holds: Decisions of the President of UOKiK in the decisions database (register PLG-020; concentration decisions of PLG-021 flagged), from bronze.uokik_decisions_entries (the newest landed export of the view WWW-wszystkie, the owner's manual drop, D43, O48). Grain: unid x category_key (a categorised view lists a multi-category document once per category; 27 such decisions in the export of 30 Nov 2026). Decision number and date (only the value after their labels, only in a closed shape: number_status / date_status), department signature (the letters that start the number), year, category, link to the decision's page. History: decision years 2000-2026 (Dev trial 46455501126). No party or subject text (a party can be a natural person; the cell stays in Bronze), no PDFs. Completeness: tests/uokik_decisions_complete.sql and tests/uokik_decisions_entries_in_silver.sql.
- And these declared checks hold: unique, not_null(unid), not_null(category_key), not_null(number_status), accepted_values(number_status), not_null(date_status), accepted_values(date_status), not_null(decision_year), not_null(category), not_null(raw_sha256)
- And test `uokik_decisions_complete` passes: uokik_decisions (PLG-020, PLG-021): every category in Silver holds exactly the decisions the view states for it (@descendants of a category counts its documents only; equal for all 12 categories of the export of 30 Nov 2026), and Silver is not empty.
- And test `uokik_decisions_entries_in_silver` passes: uokik_decisions: every decision entry (@unid) of the newest Bronze export yields one Silver row, and every Bronze entity (export) yields Silver rows; returns the entity with the decision entries counted on each side. A Silver filter or join that drops entries would otherwise thin the index silently.

Evidence: warehouse/models/silver/uokik_decisions/uokik_decisions.sql, warehouse/models/silver/uokik_decisions/_uokik_decisions.yml, ingestion/sources/uokik_decisions.yaml

## SI-244 silver.uprp_statistics_counts `observed`
- Given the newest accepted Bronze data of uprp_statistics
- When Silver is built
- Then `silver.uprp_statistics_counts` holds: UPRP annual reports (register EX-001), statistics tables read from the PDF text layer and checked against the tables' own sums in Bronze: applications and rights granted or registered for inventions, utility models, trademarks and industrial designs by procedure and origin, and European patents validated in Poland (total), a year, Poland. The newest report holding a checked cell wins. Grain: table_code x row_code x year. History 2015 to 2025 (validations 2017 to 2025), from the reports 2019 to 2025.
- And these declared checks hold: unique, not_null(table_code), accepted_values(table_code), not_null(row_code), accepted_values(row_code), not_null(year), not_null(event_code), accepted_values(event_code), not_null(right_code), accepted_values(right_code), not_null(procedure_code), accepted_values(procedure_code), not_null(origin_code), accepted_values(origin_code) and 3 more
- And test `uprp_statistics_counts_complete` passes: UPRP industrial-property statistics (silver.uprp_statistics_counts): each of the nine tables has its total ("Suma końcowa") for every year from the first year it has to the newest year of the model, with no gap.

Evidence: warehouse/models/silver/uprp_statistics/uprp_statistics_counts.sql, warehouse/models/silver/uprp_statistics/_uprp_statistics.yml, ingestion/sources/uprp_statistics.yaml

## SI-245 silver.ure_prices_indicators `observed`
- Given the newest accepted Bronze data of ure_prices
- When Silver is built
- Then `silver.ure_prices_indicators` holds: URE energy price indicators (register PL-ENV-020, #2870), Poland, values and units as published: average electricity sale price on the competitive market (yearly from 2008, quarterly from 2015 Q2, PLN/MWh), average household electricity price (yearly from 2012, PLN/kWh) and the average purchase prices of imported natural gas from EU/EFTA states (quarterly from 2013 Q3; PLN/m3 to 2014, PLN/MWh from 2015) and from other states (quarterly from 2023, PLN/MWh). Grain: indicator_code x period_label (a year '2025' and its quarters '2025-Q1' are separate periods). Empty cells and the dash keep value null (value_status 'empty', 'dash'), never 0. Newest copy of each page; layout and Dev trial: the model header and docs/sources/ure_prices.md.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(indicator_code), accepted_values(indicator_code), not_null(frequency), accepted_values(frequency), not_null(period_year), accepted_values(period_quarter), not_null(period_label), not_null(period_start), not_null(unit_code), accepted_values(unit_code), not_null(value_status) and 3 more
- And test `ure_prices_indicators_complete` passes: ure_prices: every page in Bronze yields Silver rows; the five series (indicator x frequency) are all there; each series has every year or quarter from its first to its last period exactly once; and no series has an empty or dashed cell between two published values (a value lost in the middle of a …

Evidence: warehouse/models/silver/ure_prices/ure_prices_indicators.sql, warehouse/models/silver/ure_prices/_ure_prices.yml, ingestion/sources/ure_prices.yaml

## SI-246 silver.uzp_bzp_days `observed`
- Given the newest accepted Bronze data of uzp_bzp
- When Silver is built
- Then `silver.uzp_bzp_days` holds: e-Zamówienia BZP landed days. Grain: entity (one notice type on one UTC publication day, <contract|result>_<YYYYMMDD>), from the newest Landing copy of each, with the notices it holds (0 for a day without notices, a marker row in Bronze) and the API's notice/stats count. gold.build_uzp_bzp takes a month only when every day of it has both types here. tests/uzp_bzp_days_complete.sql checks notices = notice/stats and one file per entity.
- And these declared checks hold: not_null(entity), unique(entity), not_null(notice_type), accepted_values(notice_type), not_null(publication_date), not_null(raw_sha256)
- And test `uzp_bzp_days_complete` passes: uzp_bzp: every landed (notice type, UTC publication day) holds exactly the number of notices the BZP API's notice/stats gave for it when it was landed, also 0 for a day without notices, and comes from one Landing file. One test per Silver model, reading only that model.

Evidence: warehouse/models/silver/uzp_bzp/uzp_bzp_days.sql, warehouse/models/silver/uzp_bzp/_uzp_bzp.yml, ingestion/sources/uzp_bzp.yaml

## SI-247 silver.uzp_bzp_notices `observed`
- Given the newest accepted Bronze data of uzp_bzp
- When Silver is built
- Then `silver.uzp_bzp_notices` holds: e-Zamówienia BZP contract notices (ContractNotice) and result notices (TenderResultNotice) published from 2026-01-01 (register PLG-022, BZP read API v1 of the Public Procurement Office; licence unresolved, internal). Grain: notice_number (the BZP notice number with its version, one row per published notice; a change is its own notice of another type, not loaded). Codes as published (client type, order type, tender type, voivodeship of the contracting authority PL02-PL32); CPV codes of the notice; contracting authorities as institutions (a subsidised authority, client type 3, keeps no name, city or ids); contractors only counted, with their provinces. Contract value (sum of the 8.2 lines of a result notice) and estimated value as published, with their currency, null when absent, unparsed or ambiguous (the line counts stay).
- And these declared checks hold: not_null(notice_number), unique(notice_number), not_null(object_id), unique(object_id), not_null(bzp_number), not_null(notice_type), accepted_values(notice_type), not_null(publication_date), accepted_values(order_type), accepted_values(organization_province), not_null(entity), not_null(raw_sha256)
- And test `uzp_bzp_currency_unmapped` passes: uzp_bzp: currencies of valued result notices without a unit_map row of the source. gold.build_uzp_bzp leaves their contract values out (it emits a currency measure only with a mapped unit), so a new currency code is listed here on every build until its unit and unit_map rows are added.
- And test `uzp_bzp_notices_days_complete` passes: uzp_bzp: every (notice type, UTC publication day) in Silver holds exactly the number of notices the BZP API's notice/stats gave for that type and day when it was landed (stats_count, carried from the Landing file), and every notice sits in the file of its own type and day.

Evidence: warehouse/models/silver/uzp_bzp/uzp_bzp_notices.sql, warehouse/models/silver/uzp_bzp/_uzp_bzp.yml, ingestion/sources/uzp_bzp.yaml

## SI-248 silver.wdi_countries `observed`
- Given the newest accepted Bronze data of world_bank_wdi
- When Silver is built
- Then `silver.wdi_countries` holds: WDI economies (countries and aggregates such as WLD, EUU) with ISO 2-alpha code, region, income group, lending category; is_aggregate when no region. One row per economy (economy_code).
- And these declared checks hold: not_null(economy_code), unique(economy_code)

Evidence: warehouse/models/silver/world_bank_wdi/wdi_countries.sql, warehouse/models/silver/world_bank_wdi/_world_bank_wdi.yml, ingestion/sources/world_bank_wdi.yaml

## SI-249 silver.wdi_indicators `observed`
- Given the newest accepted Bronze data of world_bank_wdi
- When Silver is built
- Then `silver.wdi_indicators` holds: WDI indicators with name, topic, unit, periodicity, definitions, source and licence. One row per indicator (indicator_code).
- And these declared checks hold: not_null(indicator_code), unique(indicator_code)

Evidence: warehouse/models/silver/world_bank_wdi/wdi_indicators.sql, warehouse/models/silver/world_bank_wdi/_world_bank_wdi.yml, ingestion/sources/world_bank_wdi.yaml

## SI-250 silver.wdi_observations `observed`
- Given the newest accepted Bronze data of world_bank_wdi
- When Silver is built
- Then `silver.wdi_observations` holds: WDI observations of the newest bulk archive, one row per economy × indicator × year; value as double plus the source lexeme.
- And these declared checks hold: unique, not_null(economy_code), relationships(economy_code), not_null(indicator_code), relationships(indicator_code), not_null(year)

Evidence: warehouse/models/silver/world_bank_wdi/wdi_observations.sql, warehouse/models/silver/world_bank_wdi/_world_bank_wdi.yml, ingestion/sources/world_bank_wdi.yaml

## SI-251 silver.wgi_indicators `observed`
- Given the newest accepted Bronze data of world_bank_wgi
- When Silver is built
- Then `silver.wgi_indicators` holds: WGI indicators with dimension (topic), name, definition, unit, source and licence. One row per indicator (indicator_code).
- And these declared checks hold: not_null(indicator_code), unique(indicator_code)

Evidence: warehouse/models/silver/world_bank_wgi/wgi_indicators.sql, warehouse/models/silver/world_bank_wgi/_world_bank_wgi.yml, ingestion/sources/world_bank_wgi.yaml

## SI-252 silver.wgi_observations `observed`
- Given the newest accepted Bronze data of world_bank_wgi
- When Silver is built
- Then `silver.wgi_observations` holds: Worldwide Governance Indicators of the newest bulk archive, one row per economy × indicator × year (1996, 1998, 2000, then yearly); value as double plus the source lexeme. About 214 countries and territories, no aggregates (no EU or world value). Indicator codes GOV_WGI_<dimension>.<measure>.
- And these declared checks hold: unique, not_null(economy_code), not_null(indicator_code), relationships(indicator_code), not_null(year), not_null(value), not_null(raw_sha256)

Evidence: warehouse/models/silver/world_bank_wgi/wgi_observations.sql, warehouse/models/silver/world_bank_wgi/_world_bank_wgi.yml, ingestion/sources/world_bank_wgi.yaml

## SI-253 silver.who_observations `observed`
- Given the newest accepted Bronze data of who
- When Silver is built
- Then `silver.who_observations` holds: WHO data.who.int indicators (CC BY 4.0 with WHO's additional terms) from bronze.who_observations: the newest copy of each indicator CSV (entity) — life_expectancy (WHOSIS_000001, life expectancy at birth) and hale (WHOSIS_000002, healthy life expectancy at birth), years, by sex, for every country, WHO region, World Bank income group and World, 2000-2021 (25,872 rows, Dev trial 43159213097). Grain: entity × geo_type × geo_code_m49 × year × sex. Values in years.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(geo_code_m49), not_null(geo_type), accepted_values(geo_type), accepted_values(time_type), not_null(year), not_null(sex), accepted_values(sex), accepted_values(publish_state), not_null(raw_sha256)

Evidence: warehouse/models/silver/who/who_observations.sql, warehouse/models/silver/who/_who.yml, ingestion/sources/who.yaml

## SI-254 silver.wiki_article_views `observed`
- Given the newest accepted Bronze data of wikimedia_pageviews
- When Silver is built
- Then `silver.wiki_article_views` holds: Wikimedia pageviews REST API (register CD-025, CC0 1.0): daily user views (all access) per Wikipedia article listed in seed topic_signal (wiki_article rows, pl and en), as published; the newest landed copy of an article and day wins. Grain: project x article x day. A day the API does not list has no row, never 0. Read by silver.topic_attention and the per-block Gold load (gold.wikimedia_pageviews_observations). Trial run: see ingestion/sources/wikimedia_pageviews.yaml.
- And these declared checks hold: unique, not_null(entity), not_null(project), accepted_values(project), not_null(article), not_null(day), not_null(views), not_null(source_version), not_null(raw_sha256)
- And test `wiki_article_views_complete` passes: wiki_article_views: views are non-negative integers as published, every article belongs to one Bronze entity (so the newest-copy rule, by project x article x day, picks between copies of one file and never between two articles), and no day lies after the newest landing.
- And test `wikimedia_pageviews_entities_in_silver` passes: wikimedia_pageviews: every entity in Bronze (bronze.wiki_pageviews) yields Silver rows in wiki_article_views. A file the Silver model no longer reads would otherwise drop the series silently; returns the entity missing.

Evidence: warehouse/models/silver/wikimedia_pageviews/wiki_article_views.sql, warehouse/models/silver/wikimedia_pageviews/_wikimedia_pageviews.yml, ingestion/sources/wikimedia_pageviews.yaml

## SI-255 silver.wikidata_statements `observed`
- Given the newest accepted Bronze data of wikidata
- When Silver is built
- Then `silver.wikidata_statements` holds: Wikidata (CC0) statements of the items holding a TERC code (P1653), newest copy of each SPARQL selection: P1653, P1082 population, P2046 area, P625 coordinates, P856 official website (every rank, qualifiers folded), plus labels pl/en and Wikipedia articles pl/en per item. Grain: statement_id. 31,450 rows for 3,508 items; population points in time up to 2025-06-30, mostly 2021 (census) and 2023 (Dev trial 43288241509).
- And these declared checks hold: not_null(statement_id), unique(statement_id), not_null(qid), not_null(property), accepted_values(property), not_null(rank), accepted_values(rank), not_null(raw_sha256)
- And test `wikidata_terc_several_items` passes: Wikidata TERC codes (P1653, current statements: not deprecated, no end time, item not dissolved) held by more than one item. They are different entities: silver.wikidata_terc_attributes keeps such a code only when exactly one item has a preferred-rank statement, otherwise leaves it out of Silver …

Evidence: warehouse/models/silver/wikidata/wikidata_statements.sql, warehouse/models/silver/wikidata/_wikidata.yml, ingestion/sources/wikidata.yaml

## SI-256 silver.wikidata_terc_attributes `observed`
- Given the newest accepted Bronze data of wikidata
- When Silver is built
- Then `silver.wikidata_terc_attributes` holds: Wikidata attributes of the Polish voivodeships, powiats and gminas of the current TERYT catalogue that Wikidata holds. Grain: terc_code × property; one item per code and one statement per property chosen by the explicit rule in the model header (preferred rank, latest point in time, statement id as the last tie-break), candidates and tied count what was set aside. A code held by several items is kept only when exactly one is preferred (tests/wikidata_terc_several_items.sql warns). 26,554 rows for 3,149 codes: 11 of 16 voivodeships, 366 of 380 powiats, 2,772 of 3,964 gmina-level codes (Dev trial 43288241509).
- And these declared checks hold: unique, not_null(terc_code), not_null(property), accepted_values(property), not_null(qid), not_null(value_text), accepted_values(unit_level), not_null(raw_sha256)

Evidence: warehouse/models/silver/wikidata/wikidata_terc_attributes.sql, warehouse/models/silver/wikidata/_wikidata.yml, ingestion/sources/wikidata.yaml

## SI-257 silver.wipo_ip_stats_designs `observed`
- Given the newest accepted Bronze data of wipo_ip_stats
- When Silver is built
- Then `silver.wipo_ip_stats_designs` holds: WIPO industrial design counts in applications and in registrations by office, applicant origin, Locarno class and year, 2000-2022 in the file of June 2024 (register GL-032; licence restricted, internal); only the offices that report by class, so yearly sums are not office totals. Grain: measure x office_code x origin_code x locarno_class x year.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(measure), accepted_values(measure), not_null(year), not_null(office_code), not_null(origin_code), not_null(locarno_class), accepted_values(locarno_class), not_null(value), not_null(raw_sha256)
- And test `wipo_ip_stats_designs_complete` passes: wipo_ip_stats: the newest design file holds both measures, each for at least 120 offices (140 in the file of June 2024, Dev probe 45872152431), the EUIPO (EM) in every year from 2008 to the last year, the Polish office (PL) in the last year, a last year no older than two years before the file's …
- And test `wipo_ip_stats_entities_in_silver` passes: wipo_ip_stats: every entity in Bronze yields Silver rows (patent_indicators in both patent models, design_indicators in the design model). A ZIP whose layout the Silver models no longer read would otherwise drop out silently; returns the entity and the model without rows.

Evidence: warehouse/models/silver/wipo_ip_stats/wipo_ip_stats_designs.sql, warehouse/models/silver/wipo_ip_stats/_wipo_ip_stats.yml, ingestion/sources/wipo_ip_stats.yaml

## SI-258 silver.wipo_ip_stats_patent_grants `observed`
- Given the newest accepted Bronze data of wipo_ip_stats
- When Silver is built
- Then `silver.wipo_ip_stats_patent_grants` holds: WIPO patent grants by filing office, applicant origin, technology field (35 WIPO fields and 0 Unknown) and year, 2000-2022 in the file of April 2024 (register GL-032; licence restricted, internal). Codes and counts as published. Grain: office_code x origin_code x technology_field_code x year.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(measure), not_null(year), not_null(office_code), not_null(origin_code), not_null(technology_field_code), accepted_values(technology_field_code), not_null(technology_field), not_null(value), not_null(raw_sha256)
- And test `wipo_ip_stats_entities_in_silver` passes: wipo_ip_stats: every entity in Bronze yields Silver rows (patent_indicators in both patent models, design_indicators in the design model). A ZIP whose layout the Silver models no longer read would otherwise drop out silently; returns the entity and the model without rows.
- And test `wipo_ip_stats_patent_grants_complete` passes: wipo_ip_stats: the newest patent file holds grants for at least 60 offices and 180 origins (73 and 199 in the file of April 2024, Dev probe 45872152431), every technology field 0-35, the Polish office (PL) in every year from 2000 to the last year, a last year no older than two years before the …

Evidence: warehouse/models/silver/wipo_ip_stats/wipo_ip_stats_patent_grants.sql, warehouse/models/silver/wipo_ip_stats/_wipo_ip_stats.yml, ingestion/sources/wipo_ip_stats.yaml

## SI-259 silver.wipo_ip_stats_patent_publications `observed`
- Given the newest accepted Bronze data of wipo_ip_stats
- When Silver is built
- Then `silver.wipo_ip_stats_patent_publications` holds: WIPO patent publications by filing office, applicant origin, technology field (35 WIPO fields and 0 Unknown) and year, 2000-2022 in the file of April 2024 (register GL-032; licence restricted: no republishing, internal). Codes and counts as published; field names from the ZIP's names workbook. Grain: office_code x origin_code x technology_field_code x year.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(measure), not_null(year), not_null(office_code), not_null(origin_code), not_null(technology_field_code), accepted_values(technology_field_code), not_null(technology_field), not_null(value), not_null(raw_sha256)
- And test `wipo_ip_stats_entities_in_silver` passes: wipo_ip_stats: every entity in Bronze yields Silver rows (patent_indicators in both patent models, design_indicators in the design model). A ZIP whose layout the Silver models no longer read would otherwise drop out silently; returns the entity and the model without rows.
- And test `wipo_ip_stats_patent_publications_complete` passes: wipo_ip_stats: the newest patent file holds publications for at least 80 offices and 190 origins (93 and 204 in the file of April 2024, Dev probe 45872152431), every technology field 0-35, the Polish office (PL) in every year from 2000 to the last year, a last year no older than two years before …

Evidence: warehouse/models/silver/wipo_ip_stats/wipo_ip_stats_patent_publications.sql, warehouse/models/silver/wipo_ip_stats/_wipo_ip_stats.yml, ingestion/sources/wipo_ip_stats.yaml

## SI-260 silver.wody_polskie_apgw_groundwater_bodies `observed`
- Given the newest accepted Bronze data of wody_polskie_apgw
- When Silver is built
- Then `silver.wody_polskie_apgw_groundwater_bodies` holds: Wody Polskie groundwater bodies (JCWPd) of the update of the river basin management plans (register PL-ENV-013): one row per plan cycle and JCWPd code with number, EU code, published area (km²), the river basin district code (from the code, guarded) and the published names of its districts, water regions, RZGW and water balance areas. History: the 2nd update (aPGW 2023) only. Grain: plan_cycle x jcwpd_code.
- And these declared checks hold: unique, not_null(plan_cycle), not_null(edition_date), not_null(jcwpd_code), not_null(jcwpd_number), not_null(area_km2), not_null(river_basin_district_code), accepted_values(river_basin_district_code), not_null(raw_sha256)
- And test `wody_polskie_apgw_groundwater_bodies_complete` passes: wody_polskie_apgw: a plan cycle has at least 150 groundwater bodies (Dev probe 45921328581: 174 in the 2nd update), each with a published area above 0 and with its characterisation rows (a lost layer or a renamed code fails here), and the district taken from the code is one of the districts the …

Evidence: warehouse/models/silver/wody_polskie_apgw/wody_polskie_apgw_groundwater_bodies.sql, warehouse/models/silver/wody_polskie_apgw/_wody_polskie_apgw.yml, ingestion/sources/wody_polskie_apgw.yaml

## SI-261 silver.wody_polskie_apgw_planning_units `observed`
- Given the newest accepted Bronze data of wody_polskie_apgw
- When Silver is built
- Then `silver.wody_polskie_apgw_planning_units` holds: Wody Polskie planning units of the update of the river basin management plans (register PL-ENV-013): river basin districts, water regions and RZGW areas, one row per plan cycle, unit kind and code (RBD_MS_CD, RB_MS_CD, RZGW_MS_CD) with EU code, names, parent district or covered districts and regions, competent authorities and the published area (km²). History: the 2nd update (aPGW 2023) only. Grain: plan_cycle x unit_kind x unit_code.
- And these declared checks hold: unique, not_null(plan_cycle), not_null(edition_date), not_null(unit_kind), accepted_values(unit_kind), not_null(unit_code), not_null(name_pl), not_null(area_km2), not_null(raw_sha256)
- And test `wody_polskie_apgw_planning_units_complete` passes: wody_polskie_apgw: a plan cycle has the 9 river basin districts of Poland (RBD_MS_CD 1000 to 9000), at least 20 water regions, each in one of those districts, and at least 10 RZGW areas (Dev probe 45921328581: 9, 23 and 11), each unit with a published area above 0.

Evidence: warehouse/models/silver/wody_polskie_apgw/wody_polskie_apgw_planning_units.sql, warehouse/models/silver/wody_polskie_apgw/_wody_polskie_apgw.yml, ingestion/sources/wody_polskie_apgw.yaml

## SI-262 silver.wody_polskie_apgw_surface_water_bodies `observed`
- Given the newest accepted Bronze data of wody_polskie_apgw
- When Silver is built
- Then `silver.wody_polskie_apgw_surface_water_bodies` holds: Wody Polskie surface water bodies (JCWP) of the update of the river basin management plans (register PL-ENV-013; licence cc_by_4_0_wody_polskie_apgw, dane.gov.pl dataset 599): one row per plan cycle and JCWP code with the published characterisation (name, type, river basin district and its code, water region, RZGW, RDOŚ, voivodeships, powiats and gminas with TERYT codes, groundwater bodies, status and risk assessments, designation natural / heavily modified / artificial) and the published area of the lake, transitional, coastal and reservoir bodies (km²). History: the 2nd update (aPGW 2023, geodatabase of 15 Sep 2023) only. Grain: plan_cycle x jcwp_code.
- And these declared checks hold: unique, not_null(plan_cycle), not_null(edition_date), not_null(jcwp_code), not_null(category), accepted_values(category), not_null(designation), accepted_values(designation), not_null(river_basin_district_code), accepted_values(river_basin_district_code), not_null(risk_assessment), accepted_values(risk_assessment), not_null(chemical_status), accepted_values(chemical_status) and 8 more
- And test `wody_polskie_apgw_surface_water_bodies_complete` passes: wody_polskie_apgw: a plan cycle has at least 3,000 river, 500 lake, 5 transitional and 3 coastal water bodies (Dev probe 45921328581: 3,161 RW incl. 45 reservoirs, 1,068 LW, 7 TW, 4 CW in the 2nd update); every lake, transitional, coastal and reservoir body has its published area (a lost area layer …

Evidence: warehouse/models/silver/wody_polskie_apgw/wody_polskie_apgw_surface_water_bodies.sql, warehouse/models/silver/wody_polskie_apgw/_wody_polskie_apgw.yml, ingestion/sources/wody_polskie_apgw.yaml

## SI-263 silver.world_bank_es_observations `observed`
- Given the newest accepted Bronze data of world_bank_es
- When Silver is built
- Then `silver.world_bank_es_observations` holds: World Bank Enterprise Surveys indicators (register GL-010; licence unresolved, internal) as published in World Bank Data360 dataset WB_ES (file WB_ES.csv): firm-survey estimates (corruption, finance, infrastructure, regulation, competition, gender, innovation, performance, …) by economy (ISO3 as published) and survey year, annual with irregular survey years; WB_ES_T_* indicators cover all firms, WB_ES_M_* and WB_ES_S_* manufacturing or services firms only. Breakdowns as published: sector (comp_breakdown_1), firm size (comp_breakdown_2) and other firm characteristics such as exporter and ownership type (comp_breakdown_3); '_T' total, '_Z' not applicable. Values as published, never 0 for a missing number. Grain: indicator x ref_area x sex x age x urbanisation x comp_breakdown_1 x comp_breakdown_2 x comp_breakdown_3 x unit_measure x time_period.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(database_id), accepted_values(database_id), not_null(indicator), not_null(ref_area), not_null(sex), accepted_values(sex), not_null(age), accepted_values(age), not_null(urbanisation), accepted_values(urbanisation), not_null(comp_breakdown_1) and 15 more
- And test `world_bank_es_entities_in_silver` passes: world_bank_es: every entity in Bronze yields Silver rows. A file whose layout the Silver model no longer reads would otherwise drop out silently; returns the entity without Silver rows.
- And test `world_bank_es_observations_complete` passes: world_bank_es: the newest WB_ES file holds at least 550 indicators (561 in Dev probe 45924752018), the all-firms total of bribery incidence (WB_ES_T_GRAFT3, every breakdown '_T') for at least 170 economies (181), Poland's four survey years 2009, 2013, 2019 and 2025 of it, one file version, and a …

Evidence: warehouse/models/silver/world_bank_es/world_bank_es_observations.sql, warehouse/models/silver/world_bank_es/_world_bank_es.yml, ingestion/sources/world_bank_es.yaml

## SI-264 silver.wto_stats_services_trade `observed`
- Given the newest accepted Bronze data of wto_stats
- When Silver is built
- Then `silver.wto_stats_services_trade` holds: OECD-WTO Balanced Trade in Services (BaTIS, BPM6; register GL-020; licence unresolved, internal): annual trade in services in millions of US dollars by reporter, partner, flow (X, M) and EBOPS 2010 service item, as published in the newest BaTIS BPM6 release on www.wto.org, for the rows with Poland as reporter or partner and the country-group reporters. Reported, final (with its methodology code) and balanced values side by side, never combined. final_value_methodology_label is null for the three codes the codes workbook does not list (R_OECD, E3, E4: 3,215 rows in Dev trial 45935187389). Grain: reporter_code x partner_code x flow x item_code x year.
- And these declared checks hold: unique, not_null(entity), accepted_values(entity), not_null(release), not_null(reporter_code), not_null(reporter_name), not_null(reporter_type), accepted_values(reporter_type), not_null(partner_code), not_null(partner_name), not_null(partner_type), accepted_values(partner_type), not_null(flow), accepted_values(flow) and 11 more
- And test `wto_stats_services_trade_complete` passes: wto_stats_services_trade: every year from the first to the last has Poland's total services exports and imports with the World (reporter PL, partner WL, item S, flows X and M), and every partner x flow x year that Poland reports carries the total 'S' and all twelve EBOPS 2010 main items SA … SL …

Evidence: warehouse/models/silver/wto_stats/wto_stats_services_trade.sql, warehouse/models/silver/wto_stats/_wto_stats.yml, ingestion/sources/wto_stats.yaml

## SI-265 silver.xbrl_filings_facts `observed`
- Given the newest accepted Bronze data of xbrl_filings
- When Silver is built
- Then `silver.xbrl_filings_facts` holds: Entity-level facts of ifrs-full:Revenue and ifrs-full:ProfitLoss from the xBRL-JSON documents of Polish ESEF annual reports (filings.xbrl.org; licence unresolved, internal). Grain: fxo_id × concept × period_start × period_end × unit_code; value is null when a filing states several values for the key (values_distinct > 1); comparative periods included (is_reporting_period false). 2,956 rows from 777 filings, 5,734 entity-level facts, 0 duplicate keys, 0 null keys (Dev trial 43838478762).
- And these declared checks hold: unique, not_null(fxo_id), not_null(lei), not_null(filings_for_period), not_null(concept), accepted_values(concept), not_null(period_start), not_null(period_end), not_null(unit_code), accepted_values(unit_code), not_null(values_distinct), not_null(is_reporting_period), not_null(raw_sha256)
- And test `xbrl_filings_fact_conflicts` passes: silver.xbrl_filings_facts: a filing with several candidates for one concept and unit in its reporting period. Either one period states several different values without any dimension (reason 'several values': for example the profit of the income statement and another figure tagged with the same …
- And test `xbrl_filings_facts_complete` passes: silver.xbrl_filings_facts is complete: for every filing of the current list, the entity-level facts of its newest Bronze facts document (no dimension beyond concept, entity, period and unit; a duration period; a unit; a numeric value) are all counted in Silver (sum of facts).

Evidence: warehouse/models/silver/xbrl_filings/xbrl_filings_facts.sql, warehouse/models/silver/xbrl_filings/_xbrl_filings.yml, ingestion/sources/xbrl_filings.yaml

## SI-266 silver.xbrl_filings_filings `observed`
- Given the newest accepted Bronze data of xbrl_filings
- When Silver is built
- Then `silver.xbrl_filings_filings` holds: ESEF annual financial reports of Polish issuers held by filings.xbrl.org (XBRL International; licence unresolved, internal), the newest copy of the filing list. Grain: fxo_id. The repository says it is not complete: its Polish filings were last added on 2024-07-30, so period ends 2023 and 2024 are partly held. 876 filings of 326 issuers, period ends 2020-12-31 to 2024-03-31, added 2021-06-08 to 2024-07-30 (Dev trial 43838478762).
- And these declared checks hold: not_null(fxo_id), unique(fxo_id), not_null(lei), not_null(issuer_name), not_null(period_end), not_null(country_code), accepted_values(country_code), not_null(report_standard), accepted_values(report_standard), not_null(filing_sequence), not_null(date_added), not_null(package_sha256), not_null(raw_sha256)
- And test `xbrl_filings_facts_complete` passes: silver.xbrl_filings_facts is complete: for every filing of the current list, the entity-level facts of its newest Bronze facts document (no dimension beyond concept, entity, period and unit; a duration period; a unit; a numeric value) are all counted in Silver (sum of facts).
- And test `xbrl_filings_filings_complete` passes: silver.xbrl_filings_filings is complete: every filing of the newest Bronze copy of the filing list (bronze.xbrl_filings_filings) is in Silver. One row per filing missing from Silver (fails).
- And test `xbrl_filings_lei` passes: silver.xbrl_filings_filings: the issuer's LEI (the entity the API attaches to the filing) must be the first 20 characters of the filing id, and 20 characters of A-Z and 0-9 (ISO 17442 shape). One row per filing that breaks this (fails).

Evidence: warehouse/models/silver/xbrl_filings/xbrl_filings_filings.sql, warehouse/models/silver/xbrl_filings/_xbrl_filings.yml, ingestion/sources/xbrl_filings.yaml

## SI-267 silver.zus_psz_observations `observed`
- Given the newest accepted Bronze data of zus_psz
- When Silver is built
- Then `silver.zus_psz_observations` holds: ZUS statistical portal (psz.zus.pl, register PLS-009), curated XLSX tables, newest copy of each family × period. Grain: one row per family × period_start × area_code × sex_code × breakdown_code × measure. Families: pensioners_dec and pension_amount_dec (December, A, Poland, 2018-), insured_pension (Q, by age and sex), insured_sickness_voiv (Q, Poland and voivodeships), insured_health (M, 2012-), foreign_insured (M, 2020-), payers_voiv (Q, by payer type), absence_voiv (Q). Quarterly tables only from the current year on (the portal lists only that year). area_code '00' = Poland, '_U' = voivodeship not established (included in Poland), else the TERYT voivodeship code (matched by name). breakdown_code: age group (as published, '_T' = all ages), payer type (_T, SELF, 1-9, 10-20, 21-49, 50-249, 250+) or citizenship (_T, UA). Values as published; non-numeric cells are left out.
- And these declared checks hold: unique, not_null(entity), not_null(family), accepted_values(family), not_null(frequency), accepted_values(frequency), not_null(period_start), not_null(area_code), accepted_values(area_code), not_null(sex_code), accepted_values(sex_code), not_null(breakdown_code), not_null(measure), accepted_values(measure) and 4 more
- And test `zus_psz_entities_in_silver` passes: ZUS statistical portal: every workbook in Bronze (one entity = one table family × period) yields at least one Silver row. A header or data-row text that the Silver model no longer finds (e.g. a renamed "Przeciętna wysokość na osobę" row) would otherwise drop that period silently; returns the …
- And test `zus_psz_health_months` passes: ZUS statistical portal, insured_health: the month of a row is its place in the year file (the files mistype some labels, e.g. 2026: I, II, III, VI, V, VI, VII, VII, IX). Guards that position: a file has at most 12 month rows and the label of its last row carries the Roman numeral of that row's …
- And test `zus_psz_voivodeships` passes: ZUS statistical portal: every voivodeship table period has Poland and all 16 voivodeships for each measure and breakdown. A voivodeship name the model does not know would drop that area silently from insured_sickness_voiv (whose powiat rows are left out by design); returns the family × period × …

Evidence: warehouse/models/silver/zus_psz/zus_psz_observations.sql, warehouse/models/silver/zus_psz/_zus_psz.yml, ingestion/sources/zus_psz.yaml

## SI-268 silver.zus_yearbook_tables `observed`
- Given the newest accepted Bronze data of zus_yearbook
- When Silver is built
- Then `silver.zus_yearbook_tables` holds: ZUS Rocznik Statystyczny Ubezpieczeń Społecznych (register PLS-010): curated tables of each PDF edition read from its text layer (bronze.zus_yearbook_lines, newest copy of each edition): contribution payers (Tabl. 8) and insured persons (Tabl. 9) by voivodeship, 31 December, Poland and the 16 voivodeships, 2009-2023. Grain: measure_code x area_name x period_year (each edition covers three years; editions do not overlap). Tables found by title, the table's half of a two-page spread by the title's column, values by the header's years; ZUS signs kept as cell_status without a value. Dev trial 45708846339: 510 rows, 0 duplicate or null keys, no ZUS signs.
- And these declared checks hold: unique, not_null(edition), not_null(table_code), accepted_values(table_code), not_null(measure_code), accepted_values(measure_code), not_null(unit_code), not_null(area_name), accepted_values(area_name), not_null(area_basis), accepted_values(area_basis), not_null(period_year), not_null(cell_status), accepted_values(cell_status) and 2 more
- And test `zus_yearbook_editions_in_silver` passes: zus_yearbook: every edition in Bronze yields Silver rows for both tables (payers and insured persons). A title or layout the Silver model no longer finds in a new edition would otherwise leave that edition's three years out silently; returns the edition and table without Silver rows.
- And test `zus_yearbook_tables_complete` passes: zus_yearbook: every measure has all 17 areas (Poland and the 16 voivodeships) in every year between its first and last year, with a value, and the 16 voivodeships add up to between 95 % and 100 % of Poland (exactly 100 % in the 2009-2011 edition, 96.9-99.6 % from 2012: the tables leave some payers …

Evidence: warehouse/models/silver/zus_yearbook/zus_yearbook_tables.sql, warehouse/models/silver/zus_yearbook/_zus_yearbook.yml, ingestion/sources/zus_yearbook.yaml

## Coverage: code paths and requirements

| Path | Requirements |
|---|---|
| `warehouse/entity.py` | SI-09, SI-10 |
| `warehouse/models/silver/arimr_payments/_arimr_payments.yml` | SI-21 |
| `warehouse/models/silver/arimr_payments/arimr_payments_direct_payments.sql` | SI-21 |
| `warehouse/models/silver/barometr_zawodow/_barometr_zawodow.yml` | SI-22 |
| `warehouse/models/silver/barometr_zawodow/barometr_zawodow_forecasts.sql` | SI-22 |
| `warehouse/models/silver/bis/_bis.yml` | SI-29 |
| `warehouse/models/silver/bis/bis_observations.sql` | SI-29 |
| `warehouse/models/silver/cckp_era5/_cckp_era5.yml` | SI-31 |
| `warehouse/models/silver/cckp_era5/cckp_era5_observations.sql` | SI-31 |
| `warehouse/models/silver/ceidg/_ceidg.yml` | SI-32 |
| `warehouse/models/silver/ceidg/ceidg_entry_counts.sql` | SI-32 |
| `warehouse/models/silver/cepik/_cepik.yml` | SI-33 |
| `warehouse/models/silver/cepik/cepik_vehicle_registrations.sql` | SI-33 |
| `warehouse/models/silver/cez_ari/_cez_ari.yml` | SI-34 |
| `warehouse/models/silver/cez_ari/cez_ari_weekly.sql` | SI-34 |
| `warehouse/models/silver/cez_care_reports/_cez_care_reports.yml` | SI-35 |
| `warehouse/models/silver/cez_care_reports/cez_care_values.sql` | SI-35 |
| `warehouse/models/silver/cez_open_data/_cez_open_data.yml` | SI-36, SI-39, SI-40, SI-41 |
| `warehouse/models/silver/cez_open_data/cez_covid_daily.sql` | SI-36 |
| `warehouse/models/silver/cez_open_data/cez_prescriptions.sql` | SI-39 |
| `warehouse/models/silver/cez_open_data/cez_vaccination_coverage.sql` | SI-40 |
| `warehouse/models/silver/cez_open_data/cez_vaccinations.sql` | SI-41 |
| `warehouse/models/silver/cez_registers/_cez_registers.yml` | SI-37, SI-38, SI-42 |
| `warehouse/models/silver/cez_registers/cez_medicinal_products.sql` | SI-37 |
| `warehouse/models/silver/cez_registers/cez_pharmacies.sql` | SI-38 |
| `warehouse/models/silver/cez_registers/cez_wholesalers.sql` | SI-42 |
| `warehouse/models/silver/cie_sio/_cie_sio.yml` | SI-43, SI-44, SI-45 |
| `warehouse/models/silver/cie_sio/cie_sio_graduates.sql` | SI-43 |
| `warehouse/models/silver/cie_sio/cie_sio_schools.sql` | SI-44 |
| `warehouse/models/silver/cie_sio/cie_sio_teachers.sql` | SI-45 |
| `warehouse/models/silver/crossref/_crossref.yml` | SI-48, SI-49 |
| `warehouse/models/silver/crossref/crossref_funders.sql` | SI-48 |
| `warehouse/models/silver/crossref/crossref_works_pl_counts.sql` | SI-49 |
| `warehouse/models/silver/dane_gov_pl/_dane_gov_pl.yml` | SI-50, SI-51, SI-52 |
| `warehouse/models/silver/dane_gov_pl/dane_gov_pl_dataset_categories.sql` | SI-50 |
| `warehouse/models/silver/dane_gov_pl/dane_gov_pl_datasets.sql` | SI-51 |
| `warehouse/models/silver/dane_gov_pl/dane_gov_pl_distribution_months.sql` | SI-52 |
| `warehouse/models/silver/ecb/_ecb.yml` | SI-54 |
| `warehouse/models/silver/ecb/ecb_observations.sql` | SI-54 |
| `warehouse/models/silver/eea/_eea.yml` | SI-56 |
| `warehouse/models/silver/eea/eea_ghg_inventory.sql` | SI-56 |
| `warehouse/models/silver/eli_pl/_eli_pl.yml` | SI-57 |
| `warehouse/models/silver/eli_pl/eli_pl_acts.sql` | SI-57 |
| `warehouse/models/silver/entsog/_entsog.yml` | SI-58, SI-59 |
| `warehouse/models/silver/entsog/entsog_physical_flow.sql` | SI-58 |
| `warehouse/models/silver/entsog/entsog_points.sql` | SI-59 |
| `warehouse/models/silver/epo_statistics/_epo_statistics.yml` | SI-60 |
| `warehouse/models/silver/epo_statistics/epo_statistics_counts.sql` | SI-60 |
| `warehouse/models/silver/eurostat/_eurostat.yml` | SI-61, SI-62, SI-63 |
| `warehouse/models/silver/eurostat/eurostat_codes.sql` | SI-61 |
| `warehouse/models/silver/eurostat/eurostat_dataflows.sql` | SI-62 |
| `warehouse/models/silver/eurostat/eurostat_dimensions.sql` | SI-63 |
| `warehouse/models/silver/faostat/_faostat.yml` | SI-65 |
| `warehouse/models/silver/faostat/faostat_observations.sql` | SI-65 |
| `warehouse/models/silver/gddkia_gpr/_gddkia_gpr.yml` | SI-67 |
| `warehouse/models/silver/gddkia_gpr/gddkia_gpr_sdrr.sql` | SI-67 |
| `warehouse/models/silver/gddkia_mop/_gddkia_mop.yml` | SI-68 |
| `warehouse/models/silver/gddkia_mop/gddkia_mop_rest_areas.sql` | SI-68 |
| `warehouse/models/silver/gdelt/_gdelt.yml` | SI-69 |
| `warehouse/models/silver/gdelt/gdelt_daily.sql` | SI-69 |
| `warehouse/models/silver/gdos_crfop/_gdos_crfop.yml` | SI-70 |
| `warehouse/models/silver/gdos_crfop/gdos_crfop_protected_areas.sql` | SI-70 |
| `warehouse/models/silver/gios_air_quality/_gios_air_quality.yml` | SI-72, SI-75, SI-76 |
| `warehouse/models/silver/gios_air_quality/gios_air_archive_stations.sql` | SI-72 |
| `warehouse/models/silver/gios_air_quality/gios_air_sensors.sql` | SI-75 |
| `warehouse/models/silver/gios_air_quality/gios_air_stations.sql` | SI-76 |
| `warehouse/models/silver/gios_groundwater/_gios_groundwater.yml` | SI-77, SI-78 |
| `warehouse/models/silver/gios_groundwater/gios_groundwater_points.sql` | SI-77 |
| `warehouse/models/silver/gios_groundwater/gios_groundwater_results.sql` | SI-78 |
| `warehouse/models/silver/gios_surface_water/_gios_surface_water.yml` | SI-79 |
| `warehouse/models/silver/gios_surface_water/gios_surface_water_status.sql` | SI-79 |
| `warehouse/models/silver/gis_sanitary/_gis_sanitary.yml` | SI-80 |
| `warehouse/models/silver/gis_sanitary/gis_sanitary_food_samples.sql` | SI-80 |
| `warehouse/models/silver/gpw_ebi/_gpw_ebi.yml` | SI-84 |
| `warehouse/models/silver/gpw_ebi/gpw_ebi_reports.sql` | SI-84 |
| `warehouse/models/silver/gtfs_gdansk/_gtfs_gdansk.yml` | SI-85, SI-86, SI-87 |
| `warehouse/models/silver/gtfs_gdansk/gtfs_gdansk_routes.sql` | SI-85 |
| `warehouse/models/silver/gtfs_gdansk/gtfs_gdansk_service_days.sql` | SI-86 |
| `warehouse/models/silver/gtfs_gdansk/gtfs_gdansk_stops.sql` | SI-87 |
| `warehouse/models/silver/gtfs_krakow/_gtfs_krakow.yml` | SI-88, SI-89, SI-90 |
| `warehouse/models/silver/gtfs_krakow/gtfs_krakow_routes.sql` | SI-88 |
| `warehouse/models/silver/gtfs_krakow/gtfs_krakow_service_days.sql` | SI-89 |
| `warehouse/models/silver/gtfs_krakow/gtfs_krakow_stops.sql` | SI-90 |
| `warehouse/models/silver/gtfs_poznan/_gtfs_poznan.yml` | SI-91, SI-92, SI-93 |
| `warehouse/models/silver/gtfs_poznan/gtfs_poznan_routes.sql` | SI-91 |
| `warehouse/models/silver/gtfs_poznan/gtfs_poznan_service_days.sql` | SI-92 |
| `warehouse/models/silver/gtfs_poznan/gtfs_poznan_stops.sql` | SI-93 |
| `warehouse/models/silver/gtfs_wroclaw/_gtfs_wroclaw.yml` | SI-94, SI-95, SI-96 |
| `warehouse/models/silver/gtfs_wroclaw/gtfs_wroclaw_routes.sql` | SI-94 |
| `warehouse/models/silver/gtfs_wroclaw/gtfs_wroclaw_service_days.sql` | SI-95 |
| `warehouse/models/silver/gtfs_wroclaw/gtfs_wroclaw_stops.sql` | SI-96 |
| `warehouse/models/silver/gugik_bdot10k/_gugik_bdot10k.yml` | SI-26 |
| `warehouse/models/silver/gugik_bdot10k/bdot10k_powiat_packages.sql` | SI-26 |
| `warehouse/models/silver/gugik_egib/_gugik_egib.yml` | SI-97 |
| `warehouse/models/silver/gugik_egib/gugik_egib_counts.sql` | SI-97 |
| `warehouse/models/silver/gugik_prg/_gugik_prg.yml` | SI-191 |
| `warehouse/models/silver/gugik_prg/prg_units.sql` | SI-191 |
| `warehouse/models/silver/gugik_prng/_gugik_prng.yml` | SI-192, SI-193 |
| `warehouse/models/silver/gugik_prng/prng_object_gminas.sql` | SI-192 |
| `warehouse/models/silver/gugik_prng/prng_objects.sql` | SI-193 |
| `warehouse/models/silver/gus_bdl/_gus_bdl.yml` | SI-24, SI-25 |
| `warehouse/models/silver/gus_bdl/bdl_units.sql` | SI-24 |
| `warehouse/models/silver/gus_bdl/bdl_variables.sql` | SI-25 |
| `warehouse/models/silver/gus_culture/_gus_culture.yml` | SI-102 |
| `warehouse/models/silver/gus_culture/gus_culture_tables.sql` | SI-102 |
| `warehouse/models/silver/gus_culture_participation/_gus_culture_participation.yml` | SI-101 |
| `warehouse/models/silver/gus_culture_participation/gus_culture_participation_tables.sql` | SI-101 |
| `warehouse/models/silver/gus_exam_results/_gus_exam_results.yml` | SI-103 |
| `warehouse/models/silver/gus_exam_results/gus_exam_results_eighth_grade.sql` | SI-103 |
| `warehouse/models/silver/gus_health/_gus_health.yml` | SI-104 |
| `warehouse/models/silver/gus_health/gus_health_tables.sql` | SI-104 |
| `warehouse/models/silver/gus_nsp2021/_gus_nsp2021.yml` | SI-105 |
| `warehouse/models/silver/gus_nsp2021/gus_nsp2021_tables.sql` | SI-105 |
| `warehouse/models/silver/gus_psr2020/_gus_psr2020.yml` | SI-106, SI-107 |
| `warehouse/models/silver/gus_psr2020/gus_psr2020_matrix.sql` | SI-106 |
| `warehouse/models/silver/gus_psr2020/gus_psr2020_tables.sql` | SI-107 |
| `warehouse/models/silver/gus_strateg/_gus_strateg.yml` | SI-108, SI-109 |
| `warehouse/models/silver/gus_strateg/gus_strateg_indicators.sql` | SI-108 |
| `warehouse/models/silver/gus_strateg/gus_strateg_observations.sql` | SI-109 |
| `warehouse/models/silver/gus_teryt/_gus_teryt.yml` | SI-219, SI-220 |
| `warehouse/models/silver/gus_teryt/teryt_simc.sql` | SI-219 |
| `warehouse/models/silver/gus_teryt/teryt_terc.sql` | SI-220 |
| `warehouse/models/silver/gus_tourism/_gus_tourism.yml` | SI-110 |
| `warehouse/models/silver/gus_tourism/gus_tourism_tables.sql` | SI-110 |
| `warehouse/models/silver/ilostat/_ilostat.yml` | SI-114 |
| `warehouse/models/silver/ilostat/ilostat_observations.sql` | SI-114 |
| `warehouse/models/silver/imgw_api/_imgw_api.yml` | SI-115, SI-116 |
| `warehouse/models/silver/imgw_api/imgw_api_stations.sql` | SI-115 |
| `warehouse/models/silver/imgw_api/imgw_api_synop.sql` | SI-116 |
| `warehouse/models/silver/imgw_archive/_imgw_archive.yml` | SI-118 |
| `warehouse/models/silver/imgw_archive/imgw_archive_synop_stations.sql` | SI-118 |
| `warehouse/models/silver/internet_gov_broadband/_internet_gov_broadband.yml` | SI-119 |
| `warehouse/models/silver/internet_gov_broadband/internet_gov_broadband_coverage.sql` | SI-119 |
| `warehouse/models/silver/irena_stat/_irena_stat.yml` | SI-120 |
| `warehouse/models/silver/irena_stat/irena_stat_electricity.sql` | SI-120 |
| `warehouse/models/silver/itu_datahub/_itu_datahub.yml` | SI-121 |
| `warehouse/models/silver/itu_datahub/itu_datahub_observations.sql` | SI-121 |
| `warehouse/models/silver/kgpsp_interventions/_kgpsp_interventions.yml` | SI-122 |
| `warehouse/models/silver/kgpsp_interventions/kgpsp_interventions_counts.sql` | SI-122 |
| `warehouse/models/silver/knf_banking/_knf_banking.yml` | SI-123 |
| `warehouse/models/silver/knf_banking/knf_banking_series.sql` | SI-123 |
| `warehouse/models/silver/knf_entities/_knf_entities.yml` | SI-124 |
| `warehouse/models/silver/knf_entities/knf_entities_esma_entries.sql` | SI-124 |
| `warehouse/models/silver/knf_espi/_knf_espi.yml` | SI-125 |
| `warehouse/models/silver/knf_espi/knf_espi_reports.sql` | SI-125 |
| `warehouse/models/silver/knf_pensions/_knf_pensions.yml` | SI-126 |
| `warehouse/models/silver/knf_pensions/knf_pensions_ppk_net_assets.sql` | SI-126 |
| `warehouse/models/silver/knf_warnings/_knf_warnings.yml` | SI-127 |
| `warehouse/models/silver/knf_warnings/knf_warnings_entries.sql` | SI-127 |
| `warehouse/models/silver/kowr_markets/_kowr_markets.yml` | SI-128, SI-129, SI-130 |
| `warehouse/models/silver/kowr_markets/kowr_markets_eu_prices.sql` | SI-128 |
| `warehouse/models/silver/kowr_markets/kowr_markets_exchange_offers.sql` | SI-129 |
| `warehouse/models/silver/kowr_markets/kowr_markets_fob_prices.sql` | SI-130 |
| `warehouse/models/silver/kprm_work_list/_kprm_work_list.yml` | SI-131 |
| `warehouse/models/silver/kprm_work_list/kprm_work_list_drafts.sql` | SI-131 |
| `warehouse/models/silver/krus/_krus.yml` | SI-132 |
| `warehouse/models/silver/krus/krus_benefits.sql` | SI-132 |
| `warehouse/models/silver/lasy_bdl/_lasy_bdl.yml` | SI-133, SI-134 |
| `warehouse/models/silver/lasy_bdl/lasy_bdl_districts.sql` | SI-133 |
| `warehouse/models/silver/lasy_bdl/lasy_bdl_regions.sql` | SI-134 |
| `warehouse/models/silver/mf_jst_budgets/_mf_jst_budgets.yml` | SI-135 |
| `warehouse/models/silver/mf_jst_budgets/mf_jst_budget_summary.sql` | SI-135 |
| `warehouse/models/silver/mf_public_debt/_mf_public_debt.yml` | SI-196 |
| `warehouse/models/silver/mf_public_debt/public_debt.sql` | SI-196 |
| `warehouse/models/silver/mf_state_budget/_mf_state_budget.yml` | SI-30 |
| `warehouse/models/silver/mf_state_budget/budget_execution.sql` | SI-30 |
| `warehouse/models/silver/mf_treasury_debt/_mf_treasury_debt.yml` | SI-223 |
| `warehouse/models/silver/mf_treasury_debt/treasury_debt.sql` | SI-223 |
| `warehouse/models/silver/mrirw_zsrir/_mrirw_zsrir.yml` | SI-136 |
| `warehouse/models/silver/mrirw_zsrir/mrirw_zsrir_prices.sql` | SI-136 |
| `warehouse/models/silver/mrpips_social_assistance/_mrpips_social_assistance.yml` | SI-138 |
| `warehouse/models/silver/mrpips_social_assistance/mrpips_social_assistance_tables.sql` | SI-138 |
| `warehouse/models/silver/mrpips_unemployment/_mrpips_unemployment.yml` | SI-137 |
| `warehouse/models/silver/mrpips_unemployment/mrpips_registered_unemployment.sql` | SI-137 |
| `warehouse/models/silver/ms_isws/_ms_isws.yml` | SI-139 |
| `warehouse/models/silver/ms_isws/ms_isws_tables.sql` | SI-139 |
| `warehouse/models/silver/ms_krs/_ms_krs.yml` | SI-140 |
| `warehouse/models/silver/ms_krs/ms_krs_entities.sql` | SI-140 |
| `warehouse/models/silver/mz_health_bulletin/_mz_health_bulletin.yml` | SI-141, SI-142 |
| `warehouse/models/silver/mz_health_bulletin/mz_health_bulletin_sheets.sql` | SI-141 |
| `warehouse/models/silver/mz_health_bulletin/mz_health_bulletin_tables.sql` | SI-142 |
| `warehouse/models/silver/nbp/_nbp.yml` | SI-150, SI-151 |
| `warehouse/models/silver/nbp/nbp_fx_rates.sql` | SI-150 |
| `warehouse/models/silver/nbp/nbp_gold_fixings.sql` | SI-151 |
| `warehouse/models/silver/nbp_banking/_nbp_banking.yml` | SI-143, SI-144, SI-145 |
| `warehouse/models/silver/nbp_banking/nbp_banking_capital_adequacy.sql` | SI-143 |
| `warehouse/models/silver/nbp_banking/nbp_banking_credit_survey.sql` | SI-144 |
| `warehouse/models/silver/nbp_banking/nbp_banking_sector.sql` | SI-145 |
| `warehouse/models/silver/nbp_bop/_nbp_bop.yml` | SI-146, SI-147 |
| `warehouse/models/silver/nbp_bop/nbp_bop_observations.sql` | SI-146 |
| `warehouse/models/silver/nbp_bop/nbp_bop_services.sql` | SI-147 |
| `warehouse/models/silver/nbp_financial/_nbp_financial.yml` | SI-148, SI-149 |
| `warehouse/models/silver/nbp_financial/nbp_financial_accounts.sql` | SI-148 |
| `warehouse/models/silver/nbp_financial/nbp_financial_investment_funds.sql` | SI-149 |
| `warehouse/models/silver/nbp_interest_rates/_nbp_interest_rates.yml` | SI-157 |
| `warehouse/models/silver/nbp_interest_rates/nbp_policy_rates.sql` | SI-157 |
| `warehouse/models/silver/nbp_markets/_nbp_markets.yml` | SI-152 |
| `warehouse/models/silver/nbp_markets/nbp_markets_auction_yields.sql` | SI-152 |
| `warehouse/models/silver/nbp_monetary/_nbp_monetary.yml` | SI-154 |
| `warehouse/models/silver/nbp_monetary/nbp_monetary_series.sql` | SI-154 |
| `warehouse/models/silver/nbp_monetary_policy/_nbp_monetary_policy.yml` | SI-153 |
| `warehouse/models/silver/nbp_monetary_policy/nbp_monetary_policy_rates.sql` | SI-153 |
| `warehouse/models/silver/nbp_payments/_nbp_payments.yml` | SI-155, SI-156 |
| `warehouse/models/silver/nbp_payments/nbp_payments_cards.sql` | SI-155 |
| `warehouse/models/silver/nbp_payments/nbp_payments_cash.sql` | SI-156 |
| `warehouse/models/silver/nbp_prices/_nbp_prices.yml` | SI-158, SI-159 |
| `warehouse/models/silver/nbp_prices/nbp_prices_core_inflation.sql` | SI-158 |
| `warehouse/models/silver/nbp_prices/nbp_prices_inflation_expectations.sql` | SI-159 |
| `warehouse/models/silver/nbp_reserves/_nbp_reserves.yml` | SI-160, SI-161 |
| `warehouse/models/silver/nbp_reserves/nbp_reserves_liquidity.sql` | SI-160 |
| `warehouse/models/silver/nbp_reserves/nbp_reserves_reserve_assets.sql` | SI-161 |
| `warehouse/models/silver/news_feeds/_news_feeds.yml` | SI-162 |
| `warehouse/models/silver/news_feeds/news_headlines.sql` | SI-162 |
| `warehouse/models/silver/nfz_contracts/_nfz_contracts.yml` | SI-163, SI-164 |
| `warehouse/models/silver/nfz_contracts/nfz_contracts_agreements.sql` | SI-163 |
| `warehouse/models/silver/nfz_contracts/nfz_contracts_providers.sql` | SI-164 |
| `warehouse/models/silver/nfz_pharmacy_refunds/_nfz_pharmacy_refunds.yml` | SI-165 |
| `warehouse/models/silver/nfz_pharmacy_refunds/nfz_ra_monthly_provisions.sql` | SI-165 |
| `warehouse/models/silver/nfz_services/_nfz_services.yml` | SI-166, SI-167 |
| `warehouse/models/silver/nfz_services/nfz_services_basic_data.sql` | SI-166 |
| `warehouse/models/silver/nfz_services/nfz_services_benefits.sql` | SI-167 |
| `warehouse/models/silver/nfz_waiting_times/_nfz_waiting_times.yml` | SI-168, SI-169, SI-170 |
| `warehouse/models/silver/nfz_waiting_times/nfz_waiting_times_monthly.sql` | SI-168 |
| `warehouse/models/silver/nfz_waiting_times/nfz_waiting_times_providers.sql` | SI-169 |
| `warehouse/models/silver/nfz_waiting_times/nfz_waiting_times_queues.sql` | SI-170 |
| `warehouse/models/silver/nid_monuments/_nid_monuments.yml` | SI-171, SI-172 |
| `warehouse/models/silver/nid_monuments/nid_monuments_decisions.sql` | SI-171 |
| `warehouse/models/silver/nid_monuments/nid_monuments_items.sql` | SI-172 |
| `warehouse/models/silver/oecd/_oecd.yml` | SI-173 |
| `warehouse/models/silver/oecd/oecd_cli.sql` | SI-173 |
| `warehouse/models/silver/openalex/_openalex.yml` | SI-174, SI-175, SI-176 |
| `warehouse/models/silver/openalex/openalex_institution_works_by_year.sql` | SI-174 |
| `warehouse/models/silver/openalex/openalex_institutions_pl.sql` | SI-175 |
| `warehouse/models/silver/openalex/openalex_works_pl_counts.sql` | SI-176 |
| `warehouse/models/silver/osm_poland/_osm_poland.yml` | SI-180 |
| `warehouse/models/silver/osm_poland/osm_poland_tag_counts.sql` | SI-180 |
| `warehouse/models/silver/otomoto/_otomoto.yml` | SI-181 |
| `warehouse/models/silver/otomoto/otomoto_series.sql` | SI-181 |
| `warehouse/models/silver/owid/_owid.yml` | SI-182, SI-183 |
| `warehouse/models/silver/owid/owid_charts.sql` | SI-182 |
| `warehouse/models/silver/owid/owid_observations.sql` | SI-183 |
| `warehouse/models/silver/pig_boreholes/_pig_boreholes.yml` | SI-184 |
| `warehouse/models/silver/pig_boreholes/pig_boreholes_boreholes.sql` | SI-184 |
| `warehouse/models/silver/pig_midas/_pig_midas.yml` | SI-185, SI-186, SI-187 |
| `warehouse/models/silver/pig_midas/pig_midas_deposits.sql` | SI-185 |
| `warehouse/models/silver/pig_midas/pig_midas_mining_areas.sql` | SI-186 |
| `warehouse/models/silver/pig_midas/pig_midas_mining_terrains.sql` | SI-187 |
| `warehouse/models/silver/pkw/_pkw.yml` | SI-188 |
| `warehouse/models/silver/pkw/pkw_results.sql` | SI-188 |
| `warehouse/models/silver/policja_statistics/_policja_statistics.yml` | SI-189 |
| `warehouse/models/silver/policja_statistics/policja_statistics_offences.sql` | SI-189 |
| `warehouse/models/silver/pse_reports/_pse_reports.yml` | SI-194, SI-195 |
| `warehouse/models/silver/pse_reports/pse_reports_his_wlk_cal.sql` | SI-194 |
| `warehouse/models/silver/pse_reports/pse_reports_rce_pln.sql` | SI-195 |
| `warehouse/models/silver/pzh_epimeld/_pzh_epimeld.yml` | SI-197 |
| `warehouse/models/silver/pzh_epimeld/pzh_epimeld_cases.sql` | SI-197 |
| `warehouse/models/silver/radon/_radon.yml` | SI-198, SI-199 |
| `warehouse/models/silver/radon/radon_courses.sql` | SI-198 |
| `warehouse/models/silver/radon/radon_institutions.sql` | SI-199 |
| `warehouse/models/silver/release_calendars/_release_calendars.yml` | SI-200 |
| `warehouse/models/silver/release_calendars/releases.sql` | SI-200 |
| `warehouse/models/silver/rpwdl/_rpwdl.yml` | SI-201, SI-202, SI-203, SI-204, SI-205 |
| `warehouse/models/silver/rpwdl/rpwdl_cells.sql` | SI-201 |
| `warehouse/models/silver/rpwdl/rpwdl_establishments.sql` | SI-202 |
| `warehouse/models/silver/rpwdl/rpwdl_practices.sql` | SI-203 |
| `warehouse/models/silver/rpwdl/rpwdl_providers.sql` | SI-204 |
| `warehouse/models/silver/rpwdl/rpwdl_units.sql` | SI-205 |
| `warehouse/models/silver/rspo/_rspo.yml` | SI-206 |
| `warehouse/models/silver/rspo/rspo_institutions.sql` | SI-206 |
| `warehouse/models/silver/sdds_calendar/_sdds_calendar.yml` | SI-207 |
| `warehouse/models/silver/sdds_calendar/sdds_calendar_releases.sql` | SI-207 |
| `warehouse/models/silver/sejm/_sejm.yml` | SI-208, SI-209, SI-210, SI-211 |
| `warehouse/models/silver/sejm/sejm_mps.sql` | SI-208 |
| `warehouse/models/silver/sejm/sejm_prints.sql` | SI-209 |
| `warehouse/models/silver/sejm/sejm_sitting_days.sql` | SI-210 |
| `warehouse/models/silver/sejm/sejm_votings.sql` | SI-211 |
| `warehouse/models/silver/senat/_senat.yml` | SI-212, SI-213, SI-214, SI-215, SI-216 |
| `warehouse/models/silver/senat/senat_clubs.sql` | SI-212 |
| `warehouse/models/silver/senat/senat_senator_votes.sql` | SI-213 |
| `warehouse/models/silver/senat/senat_senators.sql` | SI-214 |
| `warehouse/models/silver/senat/senat_sitting_days.sql` | SI-215 |
| `warehouse/models/silver/senat/senat_votes.sql` | SI-216 |
| `warehouse/models/silver/sw_statistics/_sw_statistics.yml` | SI-217 |
| `warehouse/models/silver/sw_statistics/sw_statistics_monthly.sql` | SI-217 |
| `warehouse/models/silver/ted_notices/_ted_notices.yml` | SI-218 |
| `warehouse/models/silver/ted_notices/ted_notices.sql` | SI-218 |
| `warehouse/models/silver/topics/_topics.yml` | SI-221, SI-222 |
| `warehouse/models/silver/topics/topic_attention.sql` | SI-221 |
| `warehouse/models/silver/topics/topic_volume.sql` | SI-222 |
| `warehouse/models/silver/ulc_airports/_ulc_airports.yml` | SI-224, SI-225 |
| `warehouse/models/silver/ulc_airports/ulc_airports_airports.sql` | SI-224 |
| `warehouse/models/silver/ulc_airports/ulc_airports_traffic.sql` | SI-225 |
| `warehouse/models/silver/un_sdg/_un_sdg.yml` | SI-226 |
| `warehouse/models/silver/un_sdg/un_sdg_observations.sql` | SI-226 |
| `warehouse/models/silver/un_wpp/_un_wpp.yml` | SI-227, SI-228 |
| `warehouse/models/silver/un_wpp/un_wpp_demographic_indicators.sql` | SI-227 |
| `warehouse/models/silver/un_wpp/un_wpp_population_age_groups.sql` | SI-228 |
| `warehouse/models/silver/unctad/_unctad.yml` | SI-229, SI-230, SI-231, SI-232, SI-233, SI-234, SI-235, SI-236 … |
| `warehouse/models/silver/unctad/unctad_commodity_prices.sql` | SI-229 |
| `warehouse/models/silver/unctad/unctad_digital_services_trade.sql` | SI-230 |
| `warehouse/models/silver/unctad/unctad_fdi_flows_stock.sql` | SI-231 |
| `warehouse/models/silver/unctad/unctad_liner_shipping_connectivity.sql` | SI-232 |
| `warehouse/models/silver/unctad/unctad_merchandise_trade.sql` | SI-233 |
| `warehouse/models/silver/unctad/unctad_merchant_fleet.sql` | SI-234 |
| `warehouse/models/silver/unctad/unctad_port_calls.sql` | SI-235 |
| `warehouse/models/silver/unctad/unctad_seaborne_trade.sql` | SI-236 |
| `warehouse/models/silver/unctad/unctad_services_trade.sql` | SI-237 |
| `warehouse/models/silver/undata/_undata.yml` | SI-238 |
| `warehouse/models/silver/undata/undata_syb_values.sql` | SI-238 |
| `warehouse/models/silver/undp_hdr/_undp_hdr.yml` | SI-239 |
| `warehouse/models/silver/undp_hdr/undp_hdr_indices.sql` | SI-239 |
| `warehouse/models/silver/unece/_unece.yml` | SI-240 |
| `warehouse/models/silver/unece/unece_observations.sql` | SI-240 |
| `warehouse/models/silver/unesco_uis/_unesco_uis.yml` | SI-241 |
| `warehouse/models/silver/unesco_uis/unesco_uis_observations.sql` | SI-241 |
| `warehouse/models/silver/unhcr/_unhcr.yml` | SI-242 |
| `warehouse/models/silver/unhcr/unhcr_population.sql` | SI-242 |
| `warehouse/models/silver/uokik_decisions/_uokik_decisions.yml` | SI-243 |
| `warehouse/models/silver/uokik_decisions/uokik_decisions.sql` | SI-243 |
| `warehouse/models/silver/uprp_statistics/_uprp_statistics.yml` | SI-244 |
| `warehouse/models/silver/uprp_statistics/uprp_statistics_counts.sql` | SI-244 |
| `warehouse/models/silver/ure_prices/_ure_prices.yml` | SI-245 |
| `warehouse/models/silver/ure_prices/ure_prices_indicators.sql` | SI-245 |
| `warehouse/models/silver/uzp_bzp/_uzp_bzp.yml` | SI-246, SI-247 |
| `warehouse/models/silver/uzp_bzp/uzp_bzp_days.sql` | SI-246 |
| `warehouse/models/silver/uzp_bzp/uzp_bzp_notices.sql` | SI-247 |
| `warehouse/models/silver/who/_who.yml` | SI-253 |
| `warehouse/models/silver/who/who_observations.sql` | SI-253 |
| `warehouse/models/silver/wikidata/_wikidata.yml` | SI-255, SI-256 |
| `warehouse/models/silver/wikidata/wikidata_statements.sql` | SI-255 |
| `warehouse/models/silver/wikidata/wikidata_terc_attributes.sql` | SI-256 |
| `warehouse/models/silver/wikimedia_pageviews/_wikimedia_pageviews.yml` | SI-254 |
| `warehouse/models/silver/wikimedia_pageviews/wiki_article_views.sql` | SI-254 |
| `warehouse/models/silver/wipo_ip_stats/_wipo_ip_stats.yml` | SI-257, SI-258, SI-259 |
| `warehouse/models/silver/wipo_ip_stats/wipo_ip_stats_designs.sql` | SI-257 |
| `warehouse/models/silver/wipo_ip_stats/wipo_ip_stats_patent_grants.sql` | SI-258 |
| `warehouse/models/silver/wipo_ip_stats/wipo_ip_stats_patent_publications.sql` | SI-259 |
| `warehouse/models/silver/wody_polskie_apgw/_wody_polskie_apgw.yml` | SI-260, SI-261, SI-262 |
| `warehouse/models/silver/wody_polskie_apgw/wody_polskie_apgw_groundwater_bodies.sql` | SI-260 |
| `warehouse/models/silver/wody_polskie_apgw/wody_polskie_apgw_planning_units.sql` | SI-261 |
| `warehouse/models/silver/wody_polskie_apgw/wody_polskie_apgw_surface_water_bodies.sql` | SI-262 |
| `warehouse/models/silver/world_bank_edstats/_world_bank_edstats.yml` | SI-55 |
| `warehouse/models/silver/world_bank_edstats/edstats_pisa.sql` | SI-55 |
| `warehouse/models/silver/world_bank_es/_world_bank_es.yml` | SI-263 |
| `warehouse/models/silver/world_bank_es/world_bank_es_observations.sql` | SI-263 |
| `warehouse/models/silver/world_bank_findex/_world_bank_findex.yml` | SI-66 |
| `warehouse/models/silver/world_bank_findex/findex_observations.sql` | SI-66 |
| `warehouse/models/silver/world_bank_gem/_world_bank_gem.yml` | SI-71 |
| `warehouse/models/silver/world_bank_gem/gem_observations.sql` | SI-71 |
| `warehouse/models/silver/world_bank_icp/_world_bank_icp.yml` | SI-111 |
| `warehouse/models/silver/world_bank_icp/icp_observations.sql` | SI-111 |
| `warehouse/models/silver/world_bank_ids/_world_bank_ids.yml` | SI-112, SI-113 |
| `warehouse/models/silver/world_bank_ids/ids_observations.sql` | SI-112 |
| `warehouse/models/silver/world_bank_ids/ids_series.sql` | SI-113 |
| `warehouse/models/silver/world_bank_wdi/_world_bank_wdi.yml` | SI-248, SI-249, SI-250 |
| `warehouse/models/silver/world_bank_wdi/wdi_countries.sql` | SI-248 |
| `warehouse/models/silver/world_bank_wdi/wdi_indicators.sql` | SI-249 |
| `warehouse/models/silver/world_bank_wdi/wdi_observations.sql` | SI-250 |
| `warehouse/models/silver/world_bank_wgi/_world_bank_wgi.yml` | SI-251, SI-252 |
| `warehouse/models/silver/world_bank_wgi/wgi_indicators.sql` | SI-251 |
| `warehouse/models/silver/world_bank_wgi/wgi_observations.sql` | SI-252 |
| `warehouse/models/silver/wto_stats/_wto_stats.yml` | SI-264 |
| `warehouse/models/silver/wto_stats/wto_stats_services_trade.sql` | SI-264 |
| `warehouse/models/silver/xbrl_filings/_xbrl_filings.yml` | SI-265, SI-266 |
| `warehouse/models/silver/xbrl_filings/xbrl_filings_facts.sql` | SI-265 |
| `warehouse/models/silver/xbrl_filings/xbrl_filings_filings.sql` | SI-266 |
| `warehouse/models/silver/zus_psz/_zus_psz.yml` | SI-267 |
| `warehouse/models/silver/zus_psz/zus_psz_observations.sql` | SI-267 |
| `warehouse/models/silver/zus_yearbook/_zus_yearbook.yml` | SI-268 |
| `warehouse/models/silver/zus_yearbook/zus_yearbook_tables.sql` | SI-268 |
| `warehouse/entity/bdl_observations.sql` | SI-23 |
| `warehouse/entity/biala_lista_masks.sql` | SI-27 |
| `warehouse/entity/biala_lista_taxpayer_hashes.sql` | SI-28 |
| `warehouse/entity/companies_house_poland_origin.sql` | SI-46 |
| `warehouse/entity/companies_house_snapshot_counts.sql` | SI-47 |
| `warehouse/entity/dbw_observations.sql` | SI-53 |
| `warehouse/entity/eurostat_observations.sql` | SI-64 |
| `warehouse/entity/gios_air_archive_values.sql` | SI-73 |
| `warehouse/entity/gios_air_hourly.sql` | SI-74 |
| `warehouse/entity/gleif_legal_entities.sql` | SI-81 |
| `warehouse/entity/gleif_relationships.sql` | SI-82 |
| `warehouse/entity/gleif_reporting_exceptions.sql` | SI-83 |
| `warehouse/entity/gugik_nmt_sheets.sql` | SI-98 |
| `warehouse/entity/gugik_orto_sheets.sql` | SI-99 |
| `warehouse/entity/gunb_rwdz_records.sql` | SI-100 |
| `warehouse/entity/imgw_archive_synop_daily.sql` | SI-117 |
| `warehouse/entity/opendata_locations.sql` | SI-177 |
| `warehouse/entity/opendata_organizations.sql` | SI-178 |
| `warehouse/entity/opendata_people.sql` | SI-179 |
| `warehouse/entity/prg_address_points.sql` | SI-190 |
| `warehouse/build.py` | SI-11, SI-12, SI-13, SI-14, SI-16 |
| `warehouse/changed.py` | SI-11 |
| `warehouse/build_queue.py` | SI-15 |
| `warehouse/declared.py` | SI-08, SI-14 |
| `warehouse/dbt_http_log.py` | SI-16 |
| `warehouse/profiles.yml` | SI-17 |
| `warehouse/dbt_project.yml` | SI-17 |
| `warehouse/models/bronze/sources.yml` | SI-09, SI-23, SI-27, SI-28, SI-53, SI-64, SI-81, SI-82 … |

Not covered by any requirement (0): none
