# Loading into Bronze: baseline requirements (draft)

Module: how Landing files are loaded into Bronze, then moved to the Archive and pruned. Scope: `ingestion/to_bronze/`,
and `ingestion/common/{bulk_bronze,bronze_files,entity_tables,databank_bronze,lineage,archive,retention}.py`.

Tags and "Enforced by" as in `../source-definition/requirements.md`. Counts are in `inventory.md` and `gaps.md`;
they come from declarations and code. Nothing was run for this audit.

## BR-01 Load and verify `observed`
- Given a source with files in Landing
- When its loading runs
- Then `bronze.load` loads what Bronze lacks and `bronze.verify` compares Landing with Bronze

Evidence: every declaration's `activities`. Enforced by: `run.py plan`.

## BR-02 Source-shaped, no interpretation `inferred`
- Given a source record
- When it is loaded
- Then it is one Bronze row with values kept as text, plus the raw file's SHA-256, version and ingestion time
- And casting and meaning are left to Silver

Evidence: `docs/landing.md`, `docs/playbook.md` step 3, `bulk_bronze.py` `provenance()`. Enforced by: nothing.
Whether all 148 loaders keep values as text was not checked.

## BR-03 The receipt is checked before loading `observed`
- Given a Landing or Archive file
- When a loader reads it
- Then its size and SHA-256 must match the receipt, or the run fails

Evidence: `bulk_bronze.py` `read_raw()`. Enforced by: code (shared loader; other loaders not checked).

## BR-04 Nothing is loaded twice `observed`
- Given a file already loaded or rejected
- When the load runs again
- Then nothing is appended

Evidence: `bulk_bronze.py` `load()`, `bronze_files.py` `loaded_hashes()`. Enforced by: code; `bronze.verify` warns on duplicates.

## BR-05 A file that cannot be decoded is rejected with a reason `observed`
- Given a file with an unknown layout, a decoding error or no data rows
- When it is loaded
- Then it is recorded in the source's rejected-files table and no rows are guessed

Evidence: `bulk_bronze.py` `load()`, `bronze_files.py` `record_rejections()`. Enforced by: code.
A load with rejected files still ends successfully (`observed`).

## BR-06 Verification proves completeness `observed`
- Given the newest Landing files
- When `bronze.verify` runs
- Then each is in Bronze or rejected with a reason (stated rule, `docs/playbook.md`)

Evidence: `ingestion/common/lineage.py` `main()`, used by 136 sources. Enforced by: code; the step fails when
`latest_unexplained` is not 0 (#3720). A yearly entity of `rpwdl` replaces its earlier form without a year.

## BR-07 One version or all versions, declared `observed`
- Given a new version of a file
- When it is loaded
- Then Bronze keeps only the latest version, or every version for an accumulating source

Evidence: `bronze_latest_only`, `all_versions`, entity tables. Enforced by: `bronze.verify`.

## BR-08 Landing is emptied only after proof `observed`
- Given a file Bronze holds
- When `landing.archive` runs
- Then it is copied to the Archive, the copy is verified, and only then it is deleted from Landing

Evidence: `ingestion/common/archive.py`, `docs/landing.md`. Enforced by: code.

## Further shared behaviour (audit 2, 23 Dec 2026)

## BR-09 A rejected newest file does not remove the previous version `inferred`
- Given a latest-only source whose newest file of an entity is rejected or not loaded
- When the prune after `bronze.load` runs
- Then the rows of the previously loaded version stay in Bronze until a newer version loads
- And the run shows a warning naming the entity

Evidence: PROPOSED, not current behaviour: today `latest.keep_digests()` keeps the newest download whether or not it loaded, and `bulk_bronze.load()` returns success after a rejection, so the previous rows are deleted (read in code, not run). Needs owner approval (questions.md Q1).

## BR-10 Latest-only prune `observed`
- Given a source with `bronze_latest_only: true`
- When `bronze.load` succeeds
- Then for every area and entity the files of the newest download are kept and rows of older loaded files are deleted, partition by partition
- And files unknown to the receipts are kept and reported; 0-row files are removed from the file list

Evidence: `run.py` `_load_latest_only()`, `ingestion/common/latest.py`.

## BR-11 Newest download in the shared loader `observed`
- Given a source loaded by the shared loader
- When the load picks files
- Then it takes every part of the newest download per entity, or every landed copy when the source keeps all versions

Evidence: `ingestion/common/bulk_bronze.py` `load()`.

## BR-12 Schema must match `observed`
- Given an existing Bronze table
- When a load declares other columns
- Then the load fails instead of changing the table

Evidence: `ingestion/common/bronze_files.py` `ensure_table()`.

## BR-13 Commits are safe to repeat `observed`
- Given a catalog or upload step that fails temporarily
- When it is retried
- Then it is retried with pauses of 2 to 40 seconds and a leftover upload of the same file is replaced, so nothing is added twice

Evidence: `ingestion/common/bronze_files.py` `retry()`, `upload()`, `commit()`.

## BR-14 Entity tables replace whole entities `observed`
- Given Eurostat, GUS BDL, GUS DBW and other entity-table sources
- When a new version of an entity is loaded
- Then one transaction drops the entity files and appends the new ones; compaction is off for these tables

Evidence: `ingestion/common/entity_tables.py` (#875).

## BR-15 DataBank archives `observed`
- Given a World Bank WGI or IDS bulk ZIP
- When it is loaded
- Then members are found by their headers; observations are one row per economy, series and year with a value; an unknown layout rejects the file

Evidence: `ingestion/common/databank_bronze.py`.

## BR-16 Report-style workbooks keep cells `observed`
- Given a small official XLSX report
- When it is loaded
- Then every non-empty cell is one record with sheet, row, column and number format as text; above the cell limit the file is refused

Evidence: `ingestion/common/xlsx_cells.py`.

## BR-17 Verification reports duplicates and publishes coverage `observed`
- Given `bronze.verify`
- When it ends
- Then duplicate loads are a warning, and a failure to publish coverage is a warning, not a failed run

Evidence: `ingestion/common/lineage.py`, `ingestion/common/coverage.py`.

## BR-18 Coverage says what each block holds `observed`
- Given a source with published blocks
- When `gold.coverage` runs
- Then each block gets one status among loaded, loading, outdated, waiting, rejected, published without data, excluded

Evidence: `ingestion/common/coverage.py`.

## BR-19 What is archived `observed`
- Given a Landing file
- When `landing.archive` runs
- Then files proven in Bronze, superseded versions, and areas declared `without_bronze` are copied to `05_archive/<source>/raw/<sha256>` (exact bytes or zstd), read back, then removed from Landing when `move` is set
- And it stops with exit 2 on its time budget and fails when Bronze holds a file that is nowhere in Landing or Archive

Evidence: `ingestion/common/archive.py`.

## BR-20 Archive retention `observed`
- Given a source with `archive_policy.retention`
- When `archive.prune` runs
- Then a version is kept if it is among the newest `keep_latest`, younger than `keep_days`, held by Bronze, still in Landing, or its version is unknown
- And `prune: delete` removes the rest with their receipts; `prune: report` only reports
- And a source without `retention` keeps everything

Evidence: `ingestion/common/retention.py`. Today 147 declarations say `report` and 1 says `delete` (checked by script).

## BR-21 Catalog budget refusal `observed`
- Given the billing cycle catalog requests have reached the refuse limit
- When a loading, verify, archive or prune activity starts
- Then it is refused with exit code 3 and no work is done, unless the owner override is set

Evidence: `ingestion/common/catalog_budget.py`, `catalog_budget.yaml`, decision D58 (#3695).

## BR-22 Time-budget continuation `inferred`
- Given a `bronze.load` that stops on its time budget with work left
- When the run continues
- Then one continuation job runs for the same source and budget

Evidence: decision D49, `.github/workflows/pipeline.yml` (workflow owned by operations).


## Source-specific decoders (`ingestion/to_bronze/`)

One requirement per source package, text from its module description (`inferred`; decoder rules were not read line by line).

## BR-23 arimr_payments load (PLS-034) `inferred`
- Given Landing files of `arimr_payments`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: ARiMR direct-payment statistics: Landing → Bronze activities (register PLS-034). bronze.load newest copy of every landed report → bronze.arimr_payments_cells (one row per table cell of the PDF's text layer); a file whose layout is not recognised is rejected, with the reason, into bronze.arimr_payments_rejected_files bronze.verify ingestion/common/lineage.py --source arimr_payments landing.archive ingestion/common/archive.py --source arimr_payments (move to Archive) archive.prune ingestion/common/retention.py --source arimr_payments (archive_policy.retention) The reports are Excel sheets printed to PDF.

Evidence: `ingestion/to_bronze/arimr_payments/__init__.py`.

## BR-24 barometr_zawodow load (PLS-030) `inferred`
- Given Landing files of `barometr_zawodow`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: Barometr Zawodów: Landing → Bronze activities (register PLS-030). bronze.load load.py → bronze.barometr_zawodow_occupations (one row per occupation printed on a poster page) bronze.verify ingestion/common/lineage.py --source barometr_zawodow landing.archive ingestion/common/archive.py --source barometr_zawodow (move to Archive) archive.prune ingestion/common/retention.py --source barometr_zawodow (archive_policy.retention)

Evidence: `ingestion/to_bronze/barometr_zawodow/__init__.py`.

## BR-25 bis load (GL-015) `inferred`
- Given Landing files of `bis`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: BIS Landing → Bronze activities. bronze.load load.py → bronze.bis_observations (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source bis landing.archive ingestion/common/archive.py --source bis (move to Archive) archive.prune ingestion/common/retention.py --source bis (archive_policy.retention) BIS bronze.load: newest Landing copy of every declared SDMX selection → bronze.bis_observations. The generic SDMX Bronze format of the OECD onboarding (bronze.oecd_observations), for the BIS SDMX REST API's ''format=sdmx-csv'' (SDMX-CSV 2.0): STRUCTURE, STRUCTURE_ID (e.g. ''BIS:WS_CBPOL(1.0)''), ACTION, the dimension columns, TIME_PERIOD, OBS_VALUE, then the series and observation attributes.

Evidence: `ingestion/to_bronze/bis/__init__.py`, `ingestion/to_bronze/bis/load.py`.

## BR-26 cckp_era5 load (GL-036) `inferred`
- Given Landing files of `cckp_era5`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: CCKP ERA5 Landing → Bronze activities. bronze.load load.py → bronze.cckp_era5_records (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source cckp_era5 landing.archive ingestion/common/archive.py --source cckp_era5 (move to Archive) archive.prune ingestion/common/retention.py --source cckp_era5 (archive_policy.retention) CCKP ERA5 bronze.load: newest Landing copy of the ERA5 selection → bronze.cckp_era5_records. The Landing file (ingestion/to_landing/cckp_era5/) is a ZIP of exact answers ''<var>_<agg>_<area>.json'' for tas and pr, monthly and annual, ''all_countries'' and ''POL_adm1''. One Bronze row per geocode x period of an answer: variable, aggregation and the dataset id's period from the member name and the receipt, the value as its JSON text (null kept as null).

Evidence: `ingestion/to_bronze/cckp_era5/__init__.py`, `ingestion/to_bronze/cckp_era5/load.py`.

## BR-27 ceidg load (PLG-014) `inferred`
- Given Landing files of `ceidg`
- When `bronze.load` runs
- Then Bronze keeps every copy or replaces whole entities (declaration)
- And it behaves as described: CEIDG Landing → Bronze activities. bronze.load load.py → bronze.ceidg_counts (one Parquet file per Landing file, every copy kept) bronze.verify ingestion/common/lineage.py --source ceidg landing.archive ingestion/common/archive.py --source ceidg (move to Archive) archive.prune ingestion/common/retention.py --source ceidg (archive_policy.retention) CEIDG bronze.load: every Landing copy of the counts → bronze.ceidg_counts. The Landing file (ingestion/to_landing/ceidg/) is one JSON document of the 102 reduced API answers of one read: ''{"api", "read_started", "reduced", "answers": [{"area", "status", "http", "count", "query"}]}''. One Bronze row per answer, values as text. Each copy is a snapshot of the register on its read day, so every copy is loaded, not only the newest (''all_versions''; the table is the history of the counts).

Evidence: `ingestion/to_bronze/ceidg/__init__.py`, `ingestion/to_bronze/ceidg/load.py`.

## BR-28 cepik load (PL-ENV-024) `inferred`
- Given Landing files of `cepik`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: CEPiK vehicle statistics: Landing → Bronze activities (register PL-ENV-024). bronze.load newest copy of every landed workbook → bronze.cepik_cells (one row per non-empty cell, shared XLSX cell shape, ingestion/common/xlsx_cells.py); a file that is not an XLSX workbook is rejected → bronze.cepik_rejected_files bronze.verify ingestion/common/lineage.py --source cepik landing.archive ingestion/common/archive.py --source cepik (move to Archive) archive.prune ingestion/common/retention.py --source cepik (archive_policy.retention)

Evidence: `ingestion/to_bronze/cepik/__init__.py`.

## BR-29 cez_ari load (PLS-039) `inferred`
- Given Landing files of `cez_ari`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: Centrum e-Zdrowia acute respiratory infections report: Landing → Bronze activities (register PLS-039). Landing is ingestion/to_landing/cez_ari/ (the newest CSV resource of dane.gov.pl dataset 3413, bulk_file pattern). bronze.load load.py → bronze.cez_ari_rows (one Parquet file per Landing file); rejections → bronze.cez_ari_rejected_files bronze.verify ingestion/common/lineage.py --source cez_ari landing.archive ingestion/common/archive.py --source cez_ari (move to Archive) archive.prune ingestion/common/retention.py --source cez_ari (archive_policy.retention)

Evidence: `ingestion/to_bronze/cez_ari/__init__.py`.

## BR-30 cez_care_reports load (PLS-040) `inferred`
- Given Landing files of `cez_care_reports`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: Centrum e-Zdrowia MZ-06 and MZ-11 statements: Landing → Bronze activities (register PLS-040). Landing is ingestion/to_landing/cez_care_reports/ (one CSV or XLSX resource per table and report year of the dane.gov.pl datasets "Zestawienia z realizacji opieki zdrowotnej nad uczniami ...", bulk_file pattern). bronze.load load.py → bronze.cez_care_reports_cells (one Parquet file per Landing file); rejections → bronze.cez_care_reports_rejected_files bronze.verify ingestion/common/lineage.py --source cez_care_reports landing.archive ingestion/common/archive.py --source cez_care_reports (move to Archive) archive.prune ingestion/common/retention.py --source cez_care_reports (archive_policy.retention)

Evidence: `ingestion/to_bronze/cez_care_reports/__init__.py`.

## BR-31 cez_open_data load (PLS-036, PLS-037, PLS-038) `inferred`
- Given Landing files of `cez_open_data`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: Centrum e-Zdrowia open data: Landing → Bronze activities (registers PLS-036, PLS-037). Landing is ingestion/to_landing/cez_open_data/ (the newest CSV resource of five series of dane.gov.pl datasets 2592, 3010, 3021 and 3248, bulk_file pattern). bronze.load load.py → bronze.cez_open_data_rows (one Parquet file per Landing file); rejections → bronze.cez_open_data_rejected_files bronze.verify ingestion/common/lineage.py --source cez_open_data landing.archive ingestion/common/archive.py --source cez_open_data (move to Archive) archive.prune ingestion/common/retention.py --source cez_open_data (archive_policy.retention)

Evidence: `ingestion/to_bronze/cez_open_data/__init__.py`.

## BR-32 cez_registers load (PLS-041, PLS-042, PLS-043) `inferred`
- Given Landing files of `cez_registers`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: Centrum e-Zdrowia registers: Landing → Bronze activities (registers PLS-041, PLS-042, PLS-043). Landing is ingestion/to_landing/cez_registers/ (the daily exports of dane.gov.pl datasets 1925, 397 and 2134). bronze.load load.py → bronze.cez_registers_pharmacies, _products, _wholesalers (one Parquet file per Landing file, allowlisted columns); rejections → bronze.cez_registers_rejected_files bronze.verify ingestion/common/lineage.py --source cez_registers landing.archive ingestion/common/archive.py --source cez_registers (move to Archive) archive.prune ingestion/common/retention.py --source cez_registers (archive_policy.retention)

Evidence: `ingestion/to_bronze/cez_registers/__init__.py`.

## BR-33 cie_sio load (PLS-022) `inferred`
- Given Landing files of `cie_sio`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: SIO archival education statistics (cie.gov.pl): Landing → Bronze activities (register PLS-022). bronze.load newest copy of every landed workbook → bronze.cie_sio_cells (one row per non-empty cell, the shared workbook-cell shape): .xlsx with ingestion/common/xlsx_cells.py, the old binary .xls with xlrd (the decoder of mrpips_social_assistance, which reads both); a file that is neither is rejected → bronze.cie_sio_rejected_files bronze.verify ingestion/common/lineage.py --source cie_sio landing.archive ingestion/common/archive.py --source cie_sio (move to Archive) archive.prune ingestion/common/retention.py --source cie_sio (archive_policy.retention)

Evidence: `ingestion/to_bronze/cie_sio/__init__.py`.

## BR-34 companies_house load (CD-014) `inferred`
- Given Landing files of `companies_house`
- When `bronze.load` runs
- Then Bronze keeps every copy or replaces whole entities (declaration)
- And it behaves as described: Companies House Landing → Bronze → Silver activities (design #875, as GLEIF and the MF white list). bronze.load entities.py: newest snapshot file → bronze.companies_house_companies (replaced), silver.companies_house_poland_origin (replaced) and silver.companies_house_snapshot_counts (one file per snapshot date, kept) bronze.verify entities.verify: the newest Landing file is in Bronze and both Silver tables, or rejected landing.archive ingestion/common/archive.py --source companies_house (move to Archive) archive.prune ingestion/common/retention.py --source companies_house (archive_policy.retention)

Evidence: `ingestion/to_bronze/companies_house/__init__.py`.

## BR-35 crossref load (CD-029) `inferred`
- Given Landing files of `crossref`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: Crossref Landing → Bronze activities. bronze.load load.py → bronze.crossref_facet_counts, bronze.crossref_funders (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source crossref landing.archive ingestion/common/archive.py --source crossref (move to Archive) archive.prune ingestion/common/retention.py --source crossref (archive_policy.retention) Crossref bronze.load: newest Landing copy of every request → bronze.crossref_facet_counts, bronze.crossref_funders. Works files (''works_pl_*'', message-type ''work-list'', ''rows=0''): one row per facet value (facet, value, count as published, the facet's ''value-count'') plus one ''_total'' row holding ''total-results''. A works file that carries work items is rejected (the selection lands counts only).

Evidence: `ingestion/to_bronze/crossref/__init__.py`, `ingestion/to_bronze/crossref/load.py`.

## BR-36 dane_gov_pl load (PLG-030) `inferred`
- Given Landing files of `dane_gov_pl`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: dane.gov.pl catalogue (register PLG-030) Landing → Bronze activities. bronze.load load.py → bronze.dane_gov_pl_datasets, bronze.dane_gov_pl_distributions (one Parquet file per Landing file; rejections in bronze.dane_gov_pl_rejected_files) bronze.verify ingestion/common/lineage.py --source dane_gov_pl landing.archive ingestion/common/archive.py --source dane_gov_pl (move to Archive) archive.prune ingestion/common/retention.py --source dane_gov_pl (archive_policy.retention)

Evidence: `ingestion/to_bronze/dane_gov_pl/__init__.py`.

## BR-37 ecb load (GL-016) `inferred`
- Given Landing files of `ecb`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: ECB Data Portal Landing → Bronze activities. bronze.load load.py → bronze.ecb_observations (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source ecb landing.archive ingestion/common/archive.py --source ecb (move to Archive) archive.prune ingestion/common/retention.py --source ecb (archive_policy.retention) ECB bronze.load: newest Landing copy of every declared SDMX selection → bronze.ecb_observations. The generic SDMX Bronze format of the OECD onboarding (bronze.oecd_observations), for the ECB Data Portal's ''format=csvdata'': KEY (flow and series key, e.g. ''EXR.D.PLN.EUR.SP00.A''), the dimension columns, TIME_PERIOD, OBS_VALUE, then the observation and series attributes.

Evidence: `ingestion/to_bronze/ecb/__init__.py`, `ingestion/to_bronze/ecb/load.py`.

## BR-38 eea load (GL-037) `inferred`
- Given Landing files of `eea`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: EEA Datahub Landing → Bronze activities. bronze.load load.py → bronze.eea_ghg_inventory (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source eea landing.archive ingestion/common/archive.py --source eea (move to Archive) archive.prune ingestion/common/retention.py --source eea (archive_policy.retention) EEA bronze.load: newest Landing copy of the greenhouse gas inventory (GovReg) CSV ZIP → bronze.eea_ghg_inventory. The ZIP (''UNFCCC_<n>_csv.zip'', ingestion/to_landing/eea/) holds one CSV, ''UNFCCC_<n>_csv/UNFCCC_v<n>.csv'', with the columns Country_code, Country, Format_name, Pollutant_name, Sector_code, Sector_name, Parent_sector_code, Unit, Year, emissions, Notation, PublicationDate, DataSource, Country_code_3: one row per country × sector × pollutant × year as reported to the UNFCCC and under the EU Governance Regulation.

Evidence: `ingestion/to_bronze/eea/__init__.py`, `ingestion/to_bronze/eea/load.py`.

## BR-39 eli_pl load (PLG-026) `inferred`
- Given Landing files of `eli_pl`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: ELI Poland (register PLG-026) Landing → Bronze activities. bronze.load load.py → bronze.eli_pl_publishers, eli_pl_acts (one Parquet file per Landing file; rejections in bronze.eli_pl_rejected_files) bronze.verify ingestion/common/lineage.py --source eli_pl landing.archive ingestion/common/archive.py --source eli_pl (move to Archive) archive.prune ingestion/common/retention.py --source eli_pl (archive_policy.retention)

Evidence: `ingestion/to_bronze/eli_pl/__init__.py`.

## BR-40 entsog load (PL-ENV-021) `inferred`
- Given Landing files of `entsog`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: ENTSOG Transparency Platform Landing → Bronze activities. bronze.load load.py → bronze.entsog_operational_data (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source entsog landing.archive ingestion/common/archive.py --source entsog (move to Archive) archive.prune ingestion/common/retention.py --source entsog (archive_policy.retention) ENTSOG bronze.load: newest Landing copy of every gas month → bronze.entsog_operational_data. Each Landing file is one ''/api/v1/operationaldatas'' answer for one operator, indicator and gas month (ingestion/to_landing/entsog/). One Bronze row per record, every field the API documents as text exactly as sent: numbers as their JSON text, booleans as ''true''/''false'', JSON null as NULL, an empty string stays empty (the API sends ''value: ""'' with ''isNA: 1'' for points without data; Silver keeps those missing, never zero).

Evidence: `ingestion/to_bronze/entsog/__init__.py`, `ingestion/to_bronze/entsog/load.py`.

## BR-41 epo_statistics load (EX-004) `inferred`
- Given Landing files of `epo_statistics`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: EPO patent statistics: Landing → Bronze activities (register EX-004). bronze.load newest copy of every landed workbook (entity <code>_<edition>, ingestion/to_landing/epo_statistics/) → bronze.epo_statistics_cells, one row per non-empty cell (ingestion/common/xlsx_cells.py), through ingestion/common/bulk_bronze.py; a file whose sheets are not its table's layout is rejected → bronze.epo_statistics_rejected_files bronze.verify ingestion/common/lineage.py --source epo_statistics landing.archive ingestion/common/archive.py --source epo_statistics (move to Archive) archive.prune ingestion/common/retention.py --source epo_statistics (archive_policy.retention) Empty cells are not rows and text cells keep their text, so neither can become 0 in Silver.

Evidence: `ingestion/to_bronze/epo_statistics/__init__.py`.

## BR-42 eurostat load (GL-001) `inferred`
- Given Landing files of `eurostat`
- When `bronze.load` runs
- Then Bronze keeps every copy or replaces whole entities (declaration)
- And it behaves as described: Eurostat Landing → Bronze → Silver activities (design #875). bronze.load entities.py: per dataset, newest Landing version → bronze.eurostat_observations and silver.eurostat_observations (warehouse/entity/eurostat_observations.sql); before it, the bulk structure metadata → bronze.eurostat_structure_items (structure.py) bronze.verify entities.verify: Landing → Bronze → Silver completeness from table metadata landing.archive ingestion/common/archive.py --source eurostat (move to Archive) archive.prune ingestion/common/retention.py --source eurostat (archive_policy.retention)

Evidence: `ingestion/to_bronze/eurostat/__init__.py`.

## BR-43 faostat load (GL-022) `inferred`
- Given Landing files of `faostat`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: FAOSTAT Landing → Bronze activities. bronze.load load.py → bronze.faostat_observations (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source faostat landing.archive ingestion/common/archive.py --source faostat (move to Archive) archive.prune ingestion/common/retention.py --source faostat (archive_policy.retention) FAOSTAT bronze.load: newest Landing copy of every declared domain zip → bronze.faostat_observations. Each FAOSTAT bulk zip ("<Domain>_E_All_Data_(Normalized).zip") holds one data CSV, ''<Domain>_E_All_Data_(Normalized).csv'', with the columns Area Code, Area Code (M49), Area, Item Code, Item, Element Code, Element, Year Code, Year, [Source Code, Source,] Unit, Value, Flag, Note, plus small code lists (AreaCodes, Elements, Flags, ItemCodes, Sources) that repeat the labels of the data file and are not loaded.

Evidence: `ingestion/to_bronze/faostat/__init__.py`, `ingestion/to_bronze/faostat/load.py`.

## BR-44 gddkia_gpr load (PL-ENV-022) `inferred`
- Given Landing files of `gddkia_gpr`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: GDDKiA Generalny Pomiar Ruchu: Landing → Bronze activities (register PL-ENV-022). bronze.load newest copy of every landed file → bronze.gddkia_gpr_cells: one row per non-empty cell, in the shared workbook-cell shape (ingestion/common/gus_publications.py bronze_columns, member empty); .xlsx through ingestion/common/xlsx_cells.py, the 2020/21 .xls files through xlrd (requirements.txt). A file that is neither workbook is rejected → bronze.gddkia_gpr_rejected_files bronze.verify ingestion/common/lineage.py --source gddkia_gpr landing.archive ingestion/common/archive.py --source gddkia_gpr (move to Archive) archive.prune ingestion/common/retention.py --source gddkia_gpr (archive_policy.retention)

Evidence: `ingestion/to_bronze/gddkia_gpr/__init__.py`.

## BR-45 gddkia_mop load (PL-ENV-023) `inferred`
- Given Landing files of `gddkia_mop`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: GDDKiA rest areas (MOP table): Landing → Bronze activities (register PL-ENV-023). bronze.load newest copy of every landed edition → bronze.gddkia_mop_cells: one row per non-empty cell, in the shared workbook-cell shape (ingestion/common/gus_publications.py bronze_columns, member empty), read by ingestion/common/xlsx_cells.py. A file that is not an XLSX workbook, or has no header row (column 1 "Lp.", with "Województwo" and "Obecna kategoria" in the same row), is rejected → bronze.gddkia_mop_rejected_files (a changed layout is never guessed) bronze.verify ingestion/common/lineage.py --source gddkia_mop landing.archive ingestion/common/archive.py --source gddkia_mop (move to Archive) archive.prune ingestion/common/retention.py --source gddkia_mop (archive_policy.retention)

Evidence: `ingestion/to_bronze/gddkia_mop/__init__.py`.

## BR-46 gdelt load (CD-030) `inferred`
- Given Landing files of `gdelt`
- When `bronze.load` runs
- Then Bronze keeps every copy or replaces whole entities (declaration)
- And it behaves as described: GDELT DOC API timelines Landing → Bronze activities. bronze.load load.py → bronze.gdelt_timeline (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source gdelt landing.archive ingestion/common/archive.py --source gdelt (move to Archive) archive.prune ingestion/common/retention.py --source gdelt (archive_policy.retention) GDELT bronze.load: every landed copy → bronze.gdelt_timeline (one row per series point). Each Landing file is one DOC 2.0 API timeline response for one topic query and mode (entity ''<topic>__volraw'' or ''<topic>__tone''): ''{"timeline": [{"series": …, "data": [{"date", "value", "norm"?}]}]}''. Values stay source text. An empty object (no article matched) loads as no rows; anything else that is not a timeline rejects the file.

Evidence: `ingestion/to_bronze/gdelt/__init__.py`, `ingestion/to_bronze/gdelt/load.py`.

## BR-47 gdos_crfop load (PL-ENV-017) `inferred`
- Given Landing files of `gdos_crfop`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: GDOŚ CRFOP: Landing → Bronze activities (register PL-ENV-017, #3662). Landing is ingestion/to_landing/gdos_crfop/ (the newest workbook of each form of dane.gov.pl dataset 471). bronze.load load.py → bronze.gdos_crfop_rows (one Parquet file per Landing file); rejections → bronze.gdos_crfop_rejected_files bronze.verify ingestion/common/lineage.py --source gdos_crfop landing.archive ingestion/common/archive.py --source gdos_crfop (move to Archive) archive.prune ingestion/common/retention.py --source gdos_crfop (archive_policy.retention)

Evidence: `ingestion/to_bronze/gdos_crfop/__init__.py`.

## BR-48 gios_air_quality load (PL-ENV-010) `inferred`
- Given Landing files of `gios_air_quality`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: GIOŚ air quality Landing → Bronze → Silver activities. bronze.load load.py → bronze.gios_air_stations, bronze.gios_air_sensors, bronze.gios_air_measurements (one Parquet file per Landing file), entities.py → silver.gios_air_hourly (a file per measurement day), then archive_load.py → bronze/silver.gios_air_archive_values (a file per year of the archive of verified values) and bronze.gios_air_archive_stations (#3119) bronze.verify ingestion/common/lineage.py --source gios_air_quality landing.archive ingestion/common/archive.py --source gios_air_quality (move to Archive) archive.prune ingestion/common/retention.py --source gios_air_quality (archive_policy.retention)

Evidence: `ingestion/to_bronze/gios_air_quality/__init__.py`.

## BR-49 gios_groundwater load (PL-ENV-012) `inferred`
- Given Landing files of `gios_groundwater`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: GIOŚ groundwater monitoring results: Landing → Bronze activities (register PL-ENV-012, #2870). Landing is ingestion/to_landing/gios_groundwater/ (the result files of dane.gov.pl dataset 1405, bulk_file pattern). bronze.load load.py → bronze.gios_groundwater_records (one Parquet file per Landing file); rejections → bronze.gios_groundwater_rejected_files bronze.verify ingestion/common/lineage.py --source gios_groundwater landing.archive ingestion/common/archive.py --source gios_groundwater (move to Archive) archive.prune ingestion/common/retention.py --source gios_groundwater (archive_policy.retention)

Evidence: `ingestion/to_bronze/gios_groundwater/__init__.py`.

## BR-50 gios_surface_water load (PL-ENV-011) `inferred`
- Given Landing files of `gios_surface_water`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: GIOŚ surface-water status assessment 2019-2024: Landing → Bronze activities (register PL-ENV-011, #3312). Landing is ingestion/to_landing/gios_surface_water/ (pages of the ArcGIS status layers, bulk_file pattern). bronze.load load.py → bronze.gios_surface_water_features (one Parquet file per Landing file); rejections → bronze.gios_surface_water_rejected_files bronze.verify ingestion/common/lineage.py --source gios_surface_water landing.archive ingestion/common/archive.py --source gios_surface_water (move to Archive) archive.prune ingestion/common/retention.py --source gios_surface_water (archive_policy.retention)

Evidence: `ingestion/to_bronze/gios_surface_water/__init__.py`.

## BR-51 gis_sanitary load (PLS-018) `inferred`
- Given Landing files of `gis_sanitary`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: GIS sanitary report (PLS-018) Landing → Bronze activities. bronze.load load.py → bronze.gis_sanitary_cells (one Parquet file per Landing file; rejections → bronze.gis_sanitary_rejected_files) bronze.verify ingestion/common/lineage.py --source gis_sanitary landing.archive ingestion/common/archive.py --source gis_sanitary (move to Archive) archive.prune ingestion/common/retention.py --source gis_sanitary (archive_policy.retention)

Evidence: `ingestion/to_bronze/gis_sanitary/__init__.py`.

## BR-52 gleif load (CD-015) `inferred`
- Given Landing files of `gleif`
- When `bronze.load` runs
- Then Bronze keeps every copy or replaces whole entities (declaration)
- And it behaves as described: GLEIF Landing → Bronze → Silver activities (design #875, as Eurostat). bronze.load entities.py: per declared file (lei2, rr, repex), newest Landing version → its Bronze table and its Silver table (warehouse/entity/gleif_*.sql) bronze.verify entities.verify: newest Landing version of each file in Bronze and Silver landing.archive ingestion/common/archive.py --source gleif (move to Archive) archive.prune ingestion/common/retention.py --source gleif (archive_policy.retention)

Evidence: `ingestion/to_bronze/gleif/__init__.py`.

## BR-53 gpw_ebi load (CD-007) `inferred`
- Given Landing files of `gpw_ebi`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: GPW EBI Landing → Bronze activities. bronze.load the newest landed copy of every day → bronze.gpw_ebi_reports (one Parquet file per Landing file, one row per report; shared decoder in ingestion/common/report_lists.py) bronze.verify ingestion/common/lineage.py --source gpw_ebi landing.archive ingestion/common/archive.py --source gpw_ebi (move to Archive) archive.prune ingestion/common/retention.py --source gpw_ebi (archive_policy.retention)

Evidence: `ingestion/to_bronze/gpw_ebi/__init__.py`.

## BR-54 gtfs_gdansk load (PL-ENV-029) `inferred`
- Given Landing files of `gtfs_gdansk`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: ZTM Gdańsk GTFS (register PL-ENV-029): Landing → Bronze activities, ingestion/common/gtfs.py. bronze.load newest copy of every landed window → bronze.gtfs_gdansk_records; rejections → bronze.gtfs_gdansk_rejected_files bronze.verify ingestion/common/lineage.py --source gtfs_gdansk landing.archive ingestion/common/archive.py --source gtfs_gdansk (move to Archive) archive.prune ingestion/common/retention.py --source gtfs_gdansk (archive_policy.retention)

Evidence: `ingestion/to_bronze/gtfs_gdansk/__init__.py`.

## BR-55 gtfs_krakow load (PL-ENV-031) `inferred`
- Given Landing files of `gtfs_krakow`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: ZTP Kraków GTFS (register PL-ENV-031): Landing → Bronze activities, ingestion/common/gtfs.py. bronze.load newest copy of every landed window → bronze.gtfs_krakow_records; rejections → bronze.gtfs_krakow_rejected_files bronze.verify ingestion/common/lineage.py --source gtfs_krakow landing.archive ingestion/common/archive.py --source gtfs_krakow (move to Archive) archive.prune ingestion/common/retention.py --source gtfs_krakow (archive_policy.retention)

Evidence: `ingestion/to_bronze/gtfs_krakow/__init__.py`.

## BR-56 gtfs_poznan load (PL-ENV-030) `inferred`
- Given Landing files of `gtfs_poznan`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: ZTM Poznań GTFS (register PL-ENV-030): Landing → Bronze activities, ingestion/common/gtfs.py. bronze.load newest copy of every landed window → bronze.gtfs_poznan_records; rejections → bronze.gtfs_poznan_rejected_files bronze.verify ingestion/common/lineage.py --source gtfs_poznan landing.archive ingestion/common/archive.py --source gtfs_poznan (move to Archive) archive.prune ingestion/common/retention.py --source gtfs_poznan (archive_policy.retention)

Evidence: `ingestion/to_bronze/gtfs_poznan/__init__.py`.

## BR-57 gtfs_wroclaw load (PL-ENV-032) `inferred`
- Given Landing files of `gtfs_wroclaw`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: Wrocław public transport GTFS (register PL-ENV-032): Landing → Bronze activities, ingestion/common/gtfs.py. bronze.load newest copy of every landed window → bronze.gtfs_wroclaw_records; rejections → bronze.gtfs_wroclaw_rejected_files bronze.verify ingestion/common/lineage.py --source gtfs_wroclaw landing.archive ingestion/common/archive.py --source gtfs_wroclaw (move to Archive) archive.prune ingestion/common/retention.py --source gtfs_wroclaw (archive_policy.retention)

Evidence: `ingestion/to_bronze/gtfs_wroclaw/__init__.py`.

## BR-58 gugik_bdot10k load (PL-ENV-003) `inferred`
- Given Landing files of `gugik_bdot10k`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: GUGiK BDOT10k Landing → Bronze activities (register PL-ENV-003). Landing is the shared bulk_file pattern (the WFS index of the powiat download packages). bronze.load load.py → bronze.bdot10k_packages (one Parquet file per Landing file); rejections → bronze.bdot10k_rejected_files bronze.verify ingestion/common/lineage.py --source gugik_bdot10k landing.archive ingestion/common/archive.py --source gugik_bdot10k (move to Archive) archive.prune ingestion/common/retention.py --source gugik_bdot10k (archive_policy.retention)

Evidence: `ingestion/to_bronze/gugik_bdot10k/__init__.py`.

## BR-59 gugik_egib load (PL-ENV-006) `inferred`
- Given Landing files of `gugik_egib`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: GUGiK KI EGiB Landing → Bronze activities (register PL-ENV-006). Landing is ingestion/to_landing/gugik_egib/ (one JSON Lines file of hits answers per feature type and run date). bronze.load load.py → bronze.gugik_egib_hits (one Parquet file per Landing file, every snapshot kept); rejections → bronze.gugik_egib_rejected_files bronze.verify ingestion/common/lineage.py --source gugik_egib landing.archive ingestion/common/archive.py --source gugik_egib (move to Archive) archive.prune ingestion/common/retention.py --source gugik_egib (archive_policy.retention)

Evidence: `ingestion/to_bronze/gugik_egib/__init__.py`.

## BR-60 gugik_nmt load (PL-ENV-005) `inferred`
- Given Landing files of `gugik_nmt`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: GUGiK elevation sheet indexes Landing → Bronze → Silver activities (design #875). bronze.load entities.py: newest complete version of each service's year → bronze.gugik_nmt_sheets and silver.gugik_nmt_sheets (one file per service and year, replaced whole) bronze.verify entities.verify: newest Landing version of every service's year in Bronze and Silver landing.archive ingestion/common/archive.py --source gugik_nmt (move to Archive) archive.prune ingestion/common/retention.py --source gugik_nmt (archive_policy.retention)

Evidence: `ingestion/to_bronze/gugik_nmt/__init__.py`.

## BR-61 gugik_orto load (PL-ENV-004) `inferred`
- Given Landing files of `gugik_orto`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: GUGiK orthophoto sheet index Landing → Bronze → Silver activities (design #875). bronze.load entities.py: newest complete year versions → bronze.gugik_orto_sheets and silver.gugik_orto_sheets (one file per year, replaced whole) bronze.verify entities.verify: newest Landing version of every year in Bronze and Silver landing.archive ingestion/common/archive.py --source gugik_orto (move to Archive) archive.prune ingestion/common/retention.py --source gugik_orto (archive_policy.retention)

Evidence: `ingestion/to_bronze/gugik_orto/__init__.py`.

## BR-62 gugik_prg load (PL-ENV-001, PL-ENV-007) `inferred`
- Given Landing files of `gugik_prg`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: GUGiK PRG Landing → Bronze activities. bronze.load load.py → bronze.prg_boundaries (one Parquet file per Landing file), then entities.py → bronze.prg_address_points and silver.prg_address_points (one file each, replaced whole; #3106) bronze.verify ingestion/common/lineage.py --source gugik_prg landing.archive ingestion/common/archive.py --source gugik_prg (move to Archive) archive.prune ingestion/common/retention.py --source gugik_prg (archive_policy.retention)

Evidence: `ingestion/to_bronze/gugik_prg/__init__.py`.

## BR-63 gugik_prng load (PL-ENV-002) `inferred`
- Given Landing files of `gugik_prng`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: GUGiK PRNG Landing → Bronze activities (register PL-ENV-002). Landing is the shared bulk_file pattern (two XLSX packages of the national part). bronze.load load.py → bronze.prng_names (one Parquet file per Landing file); rejections → bronze.prng_rejected_files bronze.verify ingestion/common/lineage.py --source gugik_prng landing.archive ingestion/common/archive.py --source gugik_prng (move to Archive) archive.prune ingestion/common/retention.py --source gugik_prng (archive_policy.retention)

Evidence: `ingestion/to_bronze/gugik_prng/__init__.py`.

## BR-64 gunb_rwdz load (PL-ENV-033) `inferred`
- Given Landing files of `gunb_rwdz`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: GUNB RWDZ (register PL-ENV-033) Landing → Bronze → Silver activities (design #875, as GLEIF). Landing is the shared bulk_file pattern (the producer's files of https://wyszukiwarka.gunb.gov.pl/pobranie.html). bronze.load entities.py: per declared file (one voivodeship), newest Landing version → bronze.gunb_rwdz_records (allowed columns only, no personal data) and silver.gunb_rwdz_records (warehouse/entity/gunb_rwdz_records.sql) bronze.verify entities.verify: newest Landing version of each file in Bronze and Silver landing.archive ingestion/common/archive.py --source gunb_rwdz (move to Archive) archive.prune ingestion/common/retention.py --source gunb_rwdz (archive_policy.retention)

Evidence: `ingestion/to_bronze/gunb_rwdz/__init__.py`.

## BR-65 gus_bdl load (PLS-001) `inferred`
- Given Landing files of `gus_bdl`
- When `bronze.load` runs
- Then Bronze keeps every copy or replaces whole entities (declaration)
- And it behaves as described: GUS BDL Landing → Bronze → Silver activities (design #875). bronze.load entities.py: per subgroup, every part of the newest complete download → bronze.bdl_observations and silver.bdl_observations (warehouse/entity/bdl_observations.sql); then the landed API metadata → bronze.bdl_metadata_variables / _units (metadata.py) bronze.verify entities.verify: Landing → Bronze → Silver completeness from table metadata landing.archive ingestion/common/archive.py --source gus_bdl (move to Archive; proof: entities.proven)

Evidence: `ingestion/to_bronze/gus_bdl/__init__.py`.

## BR-66 gus_culture load (PLS-027) `inferred`
- Given Landing files of `gus_culture`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: GUS Kultura i dziedzictwo narodowe: Landing → Bronze activities (register PLS-027). bronze.load newest copy of every landed edition → bronze.gus_culture_cells (one row per workbook cell, ingestion/common/gus_publications.py); rejections → bronze.gus_culture_rejected_files bronze.verify ingestion/common/lineage.py --source gus_culture landing.archive ingestion/common/archive.py --source gus_culture (move to Archive) archive.prune ingestion/common/retention.py --source gus_culture (archive_policy.retention)

Evidence: `ingestion/to_bronze/gus_culture/__init__.py`.

## BR-67 gus_culture_participation load (PLS-028) `inferred`
- Given Landing files of `gus_culture_participation`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: GUS Uczestnictwo ludności w kulturze: Landing → Bronze activities (register PLS-028). bronze.load newest copy of every landed edition → bronze.gus_culture_participation_cells (one row per workbook cell, ingestion/common/gus_publications.py); rejections → bronze.gus_culture_participation_rejected_files bronze.verify ingestion/common/lineage.py --source gus_culture_participation landing.archive ingestion/common/archive.py --source gus_culture_participation (move to Archive) archive.prune ingestion/common/retention.py --source gus_culture_participation (archive_policy.retention)

Evidence: `ingestion/to_bronze/gus_culture_participation/__init__.py`.

## BR-68 gus_dbw load (PLS-002) `inferred`
- Given Landing files of `gus_dbw`
- When `bronze.load` runs
- Then Bronze keeps every copy or replaces whole entities (declaration)
- And it behaves as described: GUS DBW Landing → Bronze → Silver activities (design #875, as Eurostat). bronze.load entities.py: per bulk file, newest Landing version → bronze.dbw_observations and silver.dbw_observations (warehouse/entity/dbw_observations.sql) bronze.verify entities.verify: Landing → Bronze → Silver completeness from table metadata landing.archive ingestion/common/archive.py --source gus_dbw (move to Archive) archive.prune ingestion/common/retention.py --source gus_dbw (archive_policy.retention)

Evidence: `ingestion/to_bronze/gus_dbw/__init__.py`.

## BR-69 gus_exam_results load (PLS-025) `inferred`
- Given Landing files of `gus_exam_results`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: GUS exam results (PLS-025) Landing → Bronze activities. bronze.load load.py → bronze.gus_exam_results_means (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source gus_exam_results landing.archive ingestion/common/archive.py --source gus_exam_results (move to Archive) archive.prune ingestion/common/retention.py --source gus_exam_results (archive_policy.retention)

Evidence: `ingestion/to_bronze/gus_exam_results/__init__.py`.

## BR-70 gus_health load (PLS-004) `inferred`
- Given Landing files of `gus_health`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: GUS Zdrowie i ochrona zdrowia: Landing → Bronze activities (register PLS-004, health family; #2451). bronze.load newest copy of every landed edition → bronze.gus_health_cells (one row per workbook cell, the shared shape of ingestion/common/gus_publications.py); rejections → bronze.gus_health_rejected_files bronze.verify ingestion/common/lineage.py --source gus_health landing.archive ingestion/common/archive.py --source gus_health (move to Archive) archive.prune ingestion/common/retention.py --source gus_health (archive_policy.retention) The decoder is the shared one, except for one thing seen in these files: the ZIP of the 2014 edition holds an Excel owner file next to its workbooks ("aneks tabelaryczny/~$4. Ratownictwo medyczne,...xlsx", the lock file Excel writes while a workbook is open; a few bytes, not a workbook).

Evidence: `ingestion/to_bronze/gus_health/__init__.py`.

## BR-71 gus_nsp2021 load (PLS-005) `inferred`
- Given Landing files of `gus_nsp2021`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: GUS NSP 2021 census: Landing → Bronze activities (register PLS-005). Landing is the shared bulk_file pattern. bronze.load newest copy of every declared workbook → bronze.gus_nsp2021_cells (one row per workbook cell, ingestion/common/gus_publications.py); rejections → bronze.gus_nsp2021_rejected_files bronze.verify ingestion/common/lineage.py --source gus_nsp2021 landing.archive ingestion/common/archive.py --source gus_nsp2021 (move to Archive) archive.prune ingestion/common/retention.py --source gus_nsp2021 (archive_policy.retention)

Evidence: `ingestion/to_bronze/gus_nsp2021/__init__.py`.

## BR-72 gus_psr2020 load (PLS-006) `inferred`
- Given Landing files of `gus_psr2020`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: GUS PSR 2020 agricultural census: Landing → Bronze activities (register PLS-006). Landing is the shared bulk_file pattern. bronze.load newest copy of every declared workbook → bronze.gus_psr2020_cells (one row per non-empty cell, the shared workbook-cell shape): the .xlsx table workbooks with ingestion/common/xlsx_cells.py, the old binary .xls of the "Raport z wyników" annex with xlrd (the decoder of mrpips_social_assistance, which reads both, #2922); a file that is neither is rejected → bronze.gus_psr2020_rejected_files bronze.verify ingestion/common/lineage.py --source gus_psr2020 landing.archive ingestion/common/archive.py --source gus_psr2020 (move to Archive) archive.prune ingestion/common/retention.py --source gus_psr2020 (archive_policy.retention)

Evidence: `ingestion/to_bronze/gus_psr2020/__init__.py`.

## BR-73 gus_strateg load (PLS-003) `inferred`
- Given Landing files of `gus_strateg`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: GUS STRATEG Landing → Bronze activities. bronze.load load.py → bronze.gus_strateg_records (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source gus_strateg landing.archive ingestion/common/archive.py --source gus_strateg (move to Archive) archive.prune ingestion/common/retention.py --source gus_strateg (archive_policy.retention) GUS STRATEG bronze.load: newest Landing copy of the SOR selection → bronze.gus_strateg_records. The Landing file (ingestion/to_landing/gus_strateg/) is a ZIP of exact API answers: the SOR indicator list in Polish and English, ''indicator_<id>.json'' per indicator and ''data_<id>_<dimension>_level<L>.json'' per level read.

Evidence: `ingestion/to_bronze/gus_strateg/__init__.py`, `ingestion/to_bronze/gus_strateg/load.py`.

## BR-74 gus_teryt load (PLS-007) `inferred`
- Given Landing files of `gus_teryt`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: GUS TERYT Landing → Bronze activities. bronze.load load.py → bronze.teryt_records (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source gus_teryt landing.archive ingestion/common/archive.py --source gus_teryt (move to Archive) archive.prune ingestion/common/retention.py --source gus_teryt (archive_policy.retention) GUS TERYT bronze.load: Landing full files → bronze.teryt_records. The newest Landing version of every catalogue variant (TERC_Urzedowy … WMRODZ) becomes one Parquet file ''02_bronze/gus_teryt/records/<entity>/<raw_sha256>.parquet'': the CSV member of the ZIP read by DuckDB with every column as text, mapped onto the union of the catalogue columns (absent columns stay null), plus provenance. Partitioned by entity; the table's file list is the checkpoint. Rejections: bronze.teryt_rejected_files.

Evidence: `ingestion/to_bronze/gus_teryt/__init__.py`, `ingestion/to_bronze/gus_teryt/load.py`.

## BR-75 gus_tourism load (PLS-035) `inferred`
- Given Landing files of `gus_tourism`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: GUS Turystyka: Landing → Bronze activities (register PLS-035). bronze.load newest copy of every landed edition → bronze.gus_tourism_cells (one row per workbook cell, ingestion/common/gus_publications.py); rejections → bronze.gus_tourism_rejected_files bronze.verify ingestion/common/lineage.py --source gus_tourism landing.archive ingestion/common/archive.py --source gus_tourism (move to Archive) archive.prune ingestion/common/retention.py --source gus_tourism (archive_policy.retention)

Evidence: `ingestion/to_bronze/gus_tourism/__init__.py`.

## BR-76 ilostat load (GL-023) `inferred`
- Given Landing files of `ilostat`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: ILOSTAT Landing → Bronze activities. bronze.load load.py → bronze.ilostat_observations (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source ilostat landing.archive ingestion/common/archive.py --source ilostat (move to Archive) archive.prune ingestion/common/retention.py --source ilostat (archive_policy.retention) ILOSTAT bronze.load: newest Landing copy of every declared bulk indicator file → bronze.ilostat_observations. The generic SDMX Bronze format of the OECD onboarding (bronze.oecd_observations), for ILOSTAT's bulk indicator files (''https://rplumber.ilo.org/data/indicator?id=<indicator>_<freq>&format=.csv.gz''): the dimension columns ref_area, source, indicator, sex, classif1[, classif2], then time, obs_value and the attributes obs_status, note_classif, note_indicator, note_source.

Evidence: `ingestion/to_bronze/ilostat/__init__.py`, `ingestion/to_bronze/ilostat/load.py`.

## BR-77 imgw_api load (PL-ENV-008) `inferred`
- Given Landing files of `imgw_api`
- When `bronze.load` runs
- Then Bronze keeps every copy or replaces whole entities (declaration)
- And it behaves as described: IMGW public data API Landing → Bronze activities (accumulating snapshots). bronze.load load.py → bronze.imgw_api_synop, bronze.imgw_api_meteo (every landed snapshot, one Parquet file each) bronze.verify every landed snapshot is in Bronze or rejected with a reason. The shared check (ingestion/common/lineage.py) applies the latest-only gate to sources outside its accumulating list, so this source checks membership itself with the same reads (lineage.bronze_hashes) landing.archive ingestion/common/archive.py --source imgw_api (move to Archive) archive.prune ingestion/common/retention.py --source imgw_api (archive_policy.retention)

Evidence: `ingestion/to_bronze/imgw_api/__init__.py`.

## BR-78 imgw_archive load (PL-ENV-009) `inferred`
- Given Landing files of `imgw_archive`
- When `bronze.load` runs
- Then Bronze keeps every copy or replaces whole entities (declaration)
- And it behaves as described: IMGW observation archive Landing → Bronze → Silver activities (design #875). bronze.load entities.py: newest daily synop ZIPs → bronze.imgw_archive_synop_daily and silver.imgw_archive_synop_daily (one file per entity, replaced whole) bronze.verify entities.verify: newest Landing version of every entity in Bronze and Silver landing.archive ingestion/common/archive.py --source imgw_archive (move to Archive) archive.prune ingestion/common/retention.py --source imgw_archive (archive_policy.retention)

Evidence: `ingestion/to_bronze/imgw_archive/__init__.py`.

## BR-79 internet_gov_broadband load (PL-ENV-034) `inferred`
- Given Landing files of `internet_gov_broadband`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: internet.gov.pl broadband report (PL-ENV-034) Landing → Bronze activities. bronze.load load.py → bronze.internet_gov_broadband_cells (one Parquet file per Landing file; rejections → bronze.internet_gov_broadband_rejected_files) bronze.verify ingestion/common/lineage.py --source internet_gov_broadband landing.archive ingestion/common/archive.py --source internet_gov_broadband (move to Archive) archive.prune ingestion/common/retention.py --source internet_gov_broadband (archive_policy.retention)

Evidence: `ingestion/to_bronze/internet_gov_broadband/__init__.py`.

## BR-80 irena_stat load (GL-035) `inferred`
- Given Landing files of `irena_stat`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: IRENASTAT Landing → Bronze activities. bronze.load load.py → bronze.irena_stat_electricity (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source irena_stat landing.archive ingestion/common/archive.py --source irena_stat (move to Archive) archive.prune ingestion/common/retention.py --source irena_stat (archive_policy.retention) IRENASTAT bronze.load: newest Landing copy of each table → bronze.irena_stat_electricity. The Landing file (ingestion/to_landing/irena_stat/) is a ZIP of exact PxWeb answers: ''metadata.json'' (the table's variables) and ''data_<nnn>.json'', JSON-stat 2.0 answers for parts of the countries.

Evidence: `ingestion/to_bronze/irena_stat/__init__.py`, `ingestion/to_bronze/irena_stat/load.py`.

## BR-81 itu_datahub load (GL-031) `inferred`
- Given Landing files of `itu_datahub`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: ITU DataHub Landing → Bronze activities. bronze.load load.py → bronze.itu_datahub_observations (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source itu_datahub landing.archive ingestion/common/archive.py --source itu_datahub (move to Archive) archive.prune ingestion/common/retention.py --source itu_datahub (archive_policy.retention) ITU DataHub bronze.load: newest Landing copy of the Data360 file ITU_DH.csv → bronze.itu_datahub_observations. The file (World Bank Data360, dataset ITU_DH; register GL-031) is SDMX-CSV with labels: the 41 columns of HEADER, one row per observation (indicator × economy × sex × age × urbanisation × three indicator-specific breakdowns × unit × year). Bronze keeps every row and every column as published text, the column names in lower case. DuckDB reads the CSV (no per-cell Python).

Evidence: `ingestion/to_bronze/itu_datahub/__init__.py`, `ingestion/to_bronze/itu_datahub/load.py`.

## BR-82 kgpsp_interventions load (EX-003) `inferred`
- Given Landing files of `kgpsp_interventions`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: KG PSP fire-service intervention statistics: Landing → Bronze activities (register EX-003). bronze.load newest copy of every landed standard-tables ZIP → bronze.kgpsp_interventions_cells: one row per non-empty cell (ingestion/common/xlsx_cells.py, the shared workbook-cell shape with the ZIP member) of the two tables modelled so far, found by the member's file name (MEMBER): table 1 "Zdarzenia wg rodzaju i wielkości" (incidents by type and size) and table 10 "Wypadki z ludźmi podczas pożarów i miejscowych zagrożeń" (casualties: counts of deaths and injured, no persons), each the voivodeship-level workbook (2016-2022) or the one workbook per table (gmina rows, 2023 on); the powiat and gmina copies of 2016-2022 ('1_1', '1_2', ...) and the other tables are not read.

Evidence: `ingestion/to_bronze/kgpsp_interventions/__init__.py`.

## BR-83 knf_banking load (PLG-017) `inferred`
- Given Landing files of `knf_banking`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: knf_banking Landing → Bronze activities. bronze.load load.py → bronze.knf_banking_cells (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source knf_banking landing.archive ingestion/common/archive.py --source knf_banking (move to Archive) archive.prune ingestion/common/retention.py --source knf_banking (archive_policy.retention) knf_banking bronze.load: newest Landing copy of each declared workbook → bronze.knf_banking_cells. One row per non-empty cell (sheet, row, column, source text, number format), decoded by the shared ingestion/common/xlsx_cells.py; Silver picks the cells it models. A file that is not an XLSX workbook is recorded in bronze.knf_banking_rejected_files, never loaded silently. Loader: ingestion/common/bulk_bronze.py.

Evidence: `ingestion/to_bronze/knf_banking/__init__.py`, `ingestion/to_bronze/knf_banking/load.py`.

## BR-84 knf_entities load (PLG-016) `inferred`
- Given Landing files of `knf_entities`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: KNF supervised entities (ESMA registers, PLG-016) Landing → Bronze activities. bronze.load load.py → bronze.knf_entities_esma_entries (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source knf_entities landing.archive ingestion/common/archive.py --source knf_entities (move to Archive) archive.prune ingestion/common/retention.py --source knf_entities (archive_policy.retention)

Evidence: `ingestion/to_bronze/knf_entities/__init__.py`.

## BR-85 knf_espi load (CD-006) `inferred`
- Given Landing files of `knf_espi`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: KNF ESPI Landing → Bronze activities. bronze.load the newest landed copy of every day → bronze.knf_espi_reports (one Parquet file per Landing file, one row per report; shared decoder in ingestion/common/report_lists.py) bronze.verify ingestion/common/lineage.py --source knf_espi landing.archive ingestion/common/archive.py --source knf_espi (move to Archive) archive.prune ingestion/common/retention.py --source knf_espi (archive_policy.retention)

Evidence: `ingestion/to_bronze/knf_espi/__init__.py`.

## BR-86 knf_pensions load (PLG-018) `inferred`
- Given Landing files of `knf_pensions`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: knf_pensions Landing → Bronze activities. bronze.load load.py → bronze.knf_pensions_cells (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source knf_pensions landing.archive ingestion/common/archive.py --source knf_pensions (move to Archive) archive.prune ingestion/common/retention.py --source knf_pensions (archive_policy.retention) knf_pensions bronze.load: newest Landing copy of the PPK workbook → bronze.knf_pensions_cells. One row per non-empty cell (sheet, row, column, source text, number format), decoded by the shared ingestion/common/xlsx_cells.py; Silver picks the cells it models. A file that is not an XLSX workbook is recorded in bronze.knf_pensions_rejected_files, never loaded silently. Loader: ingestion/common/bulk_bronze.py.

Evidence: `ingestion/to_bronze/knf_pensions/__init__.py`, `ingestion/to_bronze/knf_pensions/load.py`.

## BR-87 knf_warnings load (PLG-019) `inferred`
- Given Landing files of `knf_warnings`
- When `bronze.load` runs
- Then Bronze keeps every copy or replaces whole entities (declaration)
- And it behaves as described: KNF public warning list (PLG-019) Landing → Bronze activities. bronze.load load.py → bronze.knf_warnings_entries (one Parquet file per Landing file, one row per list entry) bronze.verify ingestion/common/lineage.py --source knf_warnings landing.archive ingestion/common/archive.py --source knf_warnings (move to Archive) archive.prune ingestion/common/retention.py --source knf_warnings (archive_policy.retention)

Evidence: `ingestion/to_bronze/knf_warnings/__init__.py`.

## BR-88 kowr_markets load (PLS-033) `inferred`
- Given Landing files of `kowr_markets`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: KOWR weekly grain market reports: Landing → Bronze activities (register PLS-033). bronze.load newest copy of every landed report → bronze.kowr_markets_cells (one row per cell of three tables of the PDF's text layer); a file whose tables are not recognised is rejected, with the reason, into bronze.kowr_markets_rejected_files bronze.verify ingestion/common/lineage.py --source kowr_markets landing.archive ingestion/common/archive.py --source kowr_markets (move to Archive) archive.prune ingestion/common/retention.py --source kowr_markets (archive_policy.retention) The reports (Excel tables printed to PDF; pypdf's plain text layer keeps each table row on one line, the column headers come after the rows) hold three tables that KOWR compiles and ZSRIR does not carry.

Evidence: `ingestion/to_bronze/kowr_markets/__init__.py`.

## BR-89 kprm_work_list load (PLG-034) `inferred`
- Given Landing files of `kprm_work_list`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: KPRM work list (Council of Ministers) Landing → Bronze activities. bronze.load load.py → bronze.kprm_work_list_drafts (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source kprm_work_list landing.archive ingestion/common/archive.py --source kprm_work_list (move to Archive) archive.prune ingestion/common/retention.py --source kprm_work_list (archive_policy.retention)

Evidence: `ingestion/to_bronze/kprm_work_list/__init__.py`.

## BR-90 krus load (PLS-011) `inferred`
- Given Landing files of `krus`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: krus Landing → Bronze activities. bronze.load load.py → bronze.krus_cells (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source krus landing.archive ingestion/common/archive.py --source krus (move to Archive) archive.prune ingestion/common/retention.py --source krus (archive_policy.retention) krus bronze.load: newest Landing copy of each declared workbook → bronze.krus_cells. One row per non-empty cell (sheet, row, column, source text, number format), decoded by the shared ingestion/common/xlsx_cells.py; Silver picks the cells it models. A file that is not an XLSX workbook is recorded in bronze.krus_rejected_files, never loaded silently. Loader: ingestion/common/bulk_bronze.py.

Evidence: `ingestion/to_bronze/krus/__init__.py`, `ingestion/to_bronze/krus/load.py`.

## BR-91 lasy_bdl load (PL-ENV-018) `inferred`
- Given Landing files of `lasy_bdl`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: Lasy Państwowe BDL Landing → Bronze activities (register PL-ENV-018). Landing is the shared bulk_file pattern (one WFS GetFeature response per layer: districts, regions). bronze.load load.py → bronze.lasy_bdl_features (one Parquet file per Landing file); rejections → bronze.lasy_bdl_rejected_files bronze.verify ingestion/common/lineage.py --source lasy_bdl landing.archive ingestion/common/archive.py --source lasy_bdl (move to Archive) archive.prune ingestion/common/retention.py --source lasy_bdl (archive_policy.retention)

Evidence: `ingestion/to_bronze/lasy_bdl/__init__.py`.

## BR-92 mf_biala_lista load (PLG-011) `inferred`
- Given Landing files of `mf_biala_lista`
- When `bronze.load` runs
- Then Bronze keeps every copy or replaces whole entities (declaration)
- And it behaves as described: MF VAT white list Landing → Bronze → Silver activities (design #875). bronze.load entities.py: newest flat file → bronze.biala_lista_records and silver.biala_lista_taxpayer_hashes / silver.biala_lista_masks bronze.verify entities.verify: newest Landing version in Bronze and both Silver tables landing.archive ingestion/common/archive.py --source mf_biala_lista (move to Archive) archive.prune ingestion/common/retention.py --source mf_biala_lista (archive_policy.retention)

Evidence: `ingestion/to_bronze/mf_biala_lista/__init__.py`.

## BR-93 mf_jst_budgets load (PLG-010) `inferred`
- Given Landing files of `mf_jst_budgets`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: Ministry of Finance local-government budget summaries Landing → Bronze activities. bronze.load load.py → bronze.mf_jst_budgets_cells (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source mf_jst_budgets landing.archive ingestion/common/archive.py --source mf_jst_budgets (move to Archive) archive.prune ingestion/common/retention.py --source mf_jst_budgets (archive_policy.retention)

Evidence: `ingestion/to_bronze/mf_jst_budgets/__init__.py`.

## BR-94 mf_public_debt load (PLG-009) `inferred`
- Given Landing files of `mf_public_debt`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: mf_public_debt Landing → Bronze activities. bronze.load load.py → bronze.mf_public_debt_cells (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source mf_public_debt landing.archive ingestion/common/archive.py --source mf_public_debt (move to Archive) archive.prune ingestion/common/retention.py --source mf_public_debt (archive_policy.retention) mf_public_debt bronze.load: newest Landing copy of each declared workbook → bronze.mf_public_debt_cells. One row per non-empty cell (sheet, row, column, source text, number format), decoded by the shared ingestion/common/xlsx_cells.py; Silver picks the cells it models. A file that is not an XLSX workbook is recorded in bronze.mf_public_debt_rejected_files, never loaded silently. Loader: ingestion/common/bulk_bronze.py.

Evidence: `ingestion/to_bronze/mf_public_debt/__init__.py`, `ingestion/to_bronze/mf_public_debt/load.py`.

## BR-95 mf_state_budget load (PLG-007) `inferred`
- Given Landing files of `mf_state_budget`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: mf_state_budget Landing → Bronze activities. bronze.load load.py → bronze.mf_state_budget_cells (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source mf_state_budget landing.archive ingestion/common/archive.py --source mf_state_budget (move to Archive) archive.prune ingestion/common/retention.py --source mf_state_budget (archive_policy.retention) mf_state_budget bronze.load: newest Landing copy of each declared workbook → bronze.mf_state_budget_cells. One row per non-empty cell (sheet, row, column, source text, number format), decoded by the shared ingestion/common/xlsx_cells.py; Silver picks the cells it models. A file that is not an XLSX workbook is recorded in bronze.mf_state_budget_rejected_files, never loaded silently. Loader: ingestion/common/bulk_bronze.py.

Evidence: `ingestion/to_bronze/mf_state_budget/__init__.py`, `ingestion/to_bronze/mf_state_budget/load.py`.

## BR-96 mf_treasury_debt load (PLG-008) `inferred`
- Given Landing files of `mf_treasury_debt`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: mf_treasury_debt Landing → Bronze activities. bronze.load load.py → bronze.mf_treasury_debt_cells (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source mf_treasury_debt landing.archive ingestion/common/archive.py --source mf_treasury_debt (move to Archive) archive.prune ingestion/common/retention.py --source mf_treasury_debt (archive_policy.retention)

Evidence: `ingestion/to_bronze/mf_treasury_debt/__init__.py`.

## BR-97 mrirw_zsrir load (PLS-032) `inferred`
- Given Landing files of `mrirw_zsrir`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: MRiRW ZSRIR market bulletins: Landing → Bronze activities (register PLS-032). bronze.load load.py → bronze.mrirw_zsrir_cells (one Parquet file per Landing file); rejections → bronze.mrirw_zsrir_rejected_files bronze.verify ingestion/common/lineage.py --source mrirw_zsrir landing.archive ingestion/common/archive.py --source mrirw_zsrir (move to Archive) archive.prune ingestion/common/retention.py --source mrirw_zsrir (archive_policy.retention)

Evidence: `ingestion/to_bronze/mrirw_zsrir/__init__.py`.

## BR-98 mrpips_social_assistance load (PLS-031) `inferred`
- Given Landing files of `mrpips_social_assistance`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: MRPiPS social assistance statistics: Landing → Bronze activities (register PLS-031). bronze.load newest copy of every landed report → bronze.mrpips_social_assistance_cells (one row per cell of the .xls workbook, read with xlrd, or of an .xlsx workbook); a file that is not an .xls workbook is rejected → bronze.mrpips_social_assistance_rejected_files bronze.verify ingestion/common/lineage.py --source mrpips_social_assistance landing.archive ingestion/common/archive.py --source mrpips_social_assistance (move to Archive) archive.prune ingestion/common/retention.py --source mrpips_social_assistance (archive_policy.retention)

Evidence: `ingestion/to_bronze/mrpips_social_assistance/__init__.py`.

## BR-99 mrpips_unemployment load (PLS-029) `inferred`
- Given Landing files of `mrpips_unemployment`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: MRPiPS registered unemployment Landing → Bronze activities. bronze.load load.py → bronze.mrpips_unemployment_cells (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source mrpips_unemployment landing.archive ingestion/common/archive.py --source mrpips_unemployment (move to Archive) archive.prune ingestion/common/retention.py --source mrpips_unemployment (archive_policy.retention)

Evidence: `ingestion/to_bronze/mrpips_unemployment/__init__.py`.

## BR-100 ms_isws load (PLG-031) `inferred`
- Given Landing files of `ms_isws`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: ISWS justice statistics: Landing → Bronze activities (register PLG-031). bronze.load newest copy of every landed workbook → bronze.ms_isws_cells (one row per non-empty cell of the old Excel (.xls, BIFF) workbook, read with xlrd from requirements.txt by the decoder of ingestion/to_bronze/mrpips_social_assistance/, or of an .xlsx workbook through ingestion/common/xlsx_cells.py); a file that is neither is rejected → bronze.ms_isws_rejected_files bronze.verify ingestion/common/lineage.py --source ms_isws landing.archive ingestion/common/archive.py --source ms_isws (move to Archive) archive.prune ingestion/common/retention.py --source ms_isws (archive_policy.retention) Error cells keep their Excel text (#N/A, #DIV/0!) and empty cells are not rows, so neither can become 0 in Silver.

Evidence: `ingestion/to_bronze/ms_isws/__init__.py`.

## BR-101 ms_krs load (PLG-012) `inferred`
- Given Landing files of `ms_krs`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: Open KRS API Landing → Bronze activities. bronze.load load.py → bronze.ms_krs_extracts (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source ms_krs landing.archive ingestion/common/archive.py --source ms_krs (move to Archive) archive.prune ingestion/common/retention.py --source ms_krs (archive_policy.retention) Open KRS API bronze.load: newest Landing copy of every part → bronze.ms_krs_extracts. Each file holds one JSON line per KRS number: the entity-level record that ingestion/to_landing/ms_krs/extract.py kept of the current extract (no natural persons, no addresses), or only ''http_status'' 204 or 404 for a number without a current extract. One row per line, every value as text (the main-activity codes as a JSON array).

Evidence: `ingestion/to_bronze/ms_krs/__init__.py`, `ingestion/to_bronze/ms_krs/load.py`.

## BR-102 mz_health_bulletin load (PLS-017) `inferred`
- Given Landing files of `mz_health_bulletin`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: MZ / Centrum e-Zdrowia statistical bulletin: Landing → Bronze activities (register PLS-017, #2957). bronze.load newest copy of every landed edition → bronze.mz_health_bulletin_cells (one row per non-empty cell of every sheet, ingestion/common/xlsx_cells.py, so every table is kept, modelled or not); a file that is not an XLSX workbook → bronze.mz_health_bulletin_rejected_files with the reason bronze.verify ingestion/common/lineage.py --source mz_health_bulletin landing.archive ingestion/common/archive.py --source mz_health_bulletin (move to Archive) archive.prune ingestion/common/retention.py --source mz_health_bulletin (archive_policy.retention)

Evidence: `ingestion/to_bronze/mz_health_bulletin/__init__.py`.

## BR-103 nbp load (PLG-001) `inferred`
- Given Landing files of `nbp`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: NBP Landing → Bronze activities. bronze.load load.py → bronze.nbp_observations (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source nbp landing.archive ingestion/common/archive.py --source nbp (move to Archive) archive.prune ingestion/common/retention.py --source nbp (archive_policy.retention) NBP bronze.load: Landing table-quarters → bronze.nbp_observations. Loads the newest Landing version of every entity (''A_2024Q1'' …). One Parquet file per Landing file, ''02_bronze/nbp/observations/<entity>/<raw_sha256>.parquet'', partitioned by ''table_code''; the table's file list is the checkpoint. Values stay as the source text (JSON numbers are read as text, never through floats). A superseded version of an open quarter stays in Bronze until Silver picks the newest per entity (raw_sha256 + source_version). Rejections: bronze.nbp_rejected_files.

Evidence: `ingestion/to_bronze/nbp/__init__.py`, `ingestion/to_bronze/nbp/load.py`.

## BR-104 nbp_banking load (PLG-037, PLG-038, PLG-044) `inferred`
- Given Landing files of `nbp_banking`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: NBP capital adequacy and senior loan officer survey Landing → Bronze activities. bronze.load load.py → bronze.nbp_banking_cells (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source nbp_banking landing.archive ingestion/common/archive.py --source nbp_banking (move to Archive) archive.prune ingestion/common/retention.py --source nbp_banking (archive_policy.retention)

Evidence: `ingestion/to_bronze/nbp_banking/__init__.py`.

## BR-105 nbp_bop load (PLG-002, PLG-003, PLG-048) `inferred`
- Given Landing files of `nbp_bop`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: NBP balance of payments Landing → Bronze activities. bronze.load load.py → bronze.nbp_bop_cells (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source nbp_bop landing.archive ingestion/common/archive.py --source nbp_bop (move to Archive) archive.prune ingestion/common/retention.py --source nbp_bop (archive_policy.retention) NBP balance of payments bronze.load: newest Landing copy of each workbook → bronze.nbp_bop_cells. One row per non-empty cell (sheet, row, column, source text, number format), decoded by the shared ingestion/common/xlsx_cells.py; Silver (silver.nbp_bop_observations) reads the item rows and the year and period header.

Evidence: `ingestion/to_bronze/nbp_bop/__init__.py`, `ingestion/to_bronze/nbp_bop/load.py`.

## BR-106 nbp_financial load (PLG-039, PLG-040) `inferred`
- Given Landing files of `nbp_financial`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: NBP financial accounts and investment funds Landing → Bronze activities. bronze.load load.py → bronze.nbp_financial_cells (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source nbp_financial landing.archive ingestion/common/archive.py --source nbp_financial (move to Archive) archive.prune ingestion/common/retention.py --source nbp_financial (archive_policy.retention)

Evidence: `ingestion/to_bronze/nbp_financial/__init__.py`.

## BR-107 nbp_interest_rates load (PLG-006) `inferred`
- Given Landing files of `nbp_interest_rates`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: NBP interest rates Landing → Bronze activities. bronze.load load.py → bronze.nbp_interest_rate_items (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source nbp_interest_rates landing.archive ingestion/common/archive.py --source nbp_interest_rates (move to Archive) archive.prune ingestion/common/retention.py --source nbp_interest_rates (archive_policy.retention)

Evidence: `ingestion/to_bronze/nbp_interest_rates/__init__.py`.

## BR-108 nbp_markets load (PLG-043) `inferred`
- Given Landing files of `nbp_markets`
- When `bronze.load` runs
- Then Bronze keeps every copy or replaces whole entities (declaration)
- And it behaves as described: NBP Treasury auction yields Landing → Bronze activities. bronze.load load.py → bronze.nbp_markets_cells (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source nbp_markets landing.archive ingestion/common/archive.py --source nbp_markets (move to Archive) archive.prune ingestion/common/retention.py --source nbp_markets (archive_policy.retention) NBP Treasury auction yields bronze.load: every Landing copy of rynki.xlsx → bronze.nbp_markets_cells. rynki.xlsx is a current table (yield at the last primary auction of each Treasury bill and bond line, with the auction date) that NBP overwrites after each auction, so every changed copy is a snapshot holding auctions the next copy may no longer show: the source accumulates (''all_versions=True'', no ''bronze_latest_only''), and Silver keeps every line × auction date seen in any copy.

Evidence: `ingestion/to_bronze/nbp_markets/__init__.py`, `ingestion/to_bronze/nbp_markets/load.py`.

## BR-109 nbp_monetary load (PLG-004, PLG-005) `inferred`
- Given Landing files of `nbp_monetary`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: NBP monetary and banking statistics Landing → Bronze activities. bronze.load load.py → bronze.nbp_monetary_cells (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source nbp_monetary landing.archive ingestion/common/archive.py --source nbp_monetary (move to Archive) archive.prune ingestion/common/retention.py --source nbp_monetary (archive_policy.retention)

Evidence: `ingestion/to_bronze/nbp_monetary/__init__.py`.

## BR-110 nbp_monetary_policy load (PLG-042) `inferred`
- Given Landing files of `nbp_monetary_policy`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: NBP central bank interest rates (yearly files) Landing → Bronze activities. bronze.load load.py → bronze.nbp_monetary_policy_cells (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source nbp_monetary_policy landing.archive ingestion/common/archive.py --source nbp_monetary_policy (move to Archive) archive.prune ingestion/common/retention.py --source nbp_monetary_policy (archive_policy.retention)

Evidence: `ingestion/to_bronze/nbp_monetary_policy/__init__.py`.

## BR-111 nbp_payments load (PLG-041, PLG-045) `inferred`
- Given Landing files of `nbp_payments`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: NBP cash circulation and payment cards Landing → Bronze activities. bronze.load load.py → bronze.nbp_payments_cells (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source nbp_payments landing.archive ingestion/common/archive.py --source nbp_payments (move to Archive) archive.prune ingestion/common/retention.py --source nbp_payments (archive_policy.retention)

Evidence: `ingestion/to_bronze/nbp_payments/__init__.py`.

## BR-112 nbp_prices load (PLG-035, PLG-036) `inferred`
- Given Landing files of `nbp_prices`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: NBP core inflation and inflation expectations Landing → Bronze activities. bronze.load load.py → bronze.nbp_prices_cells (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source nbp_prices landing.archive ingestion/common/archive.py --source nbp_prices (move to Archive) archive.prune ingestion/common/retention.py --source nbp_prices (archive_policy.retention)

Evidence: `ingestion/to_bronze/nbp_prices/__init__.py`.

## BR-113 nbp_reserves load (PLG-046, PLG-047) `inferred`
- Given Landing files of `nbp_reserves`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: NBP official reserve assets and reserves template Landing → Bronze activities. bronze.load load.py → bronze.nbp_reserves_cells (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source nbp_reserves landing.archive ingestion/common/archive.py --source nbp_reserves (move to Archive) archive.prune ingestion/common/retention.py --source nbp_reserves (archive_policy.retention)

Evidence: `ingestion/to_bronze/nbp_reserves/__init__.py`.

## BR-114 news_feeds load (TP-001, TP-002, TP-003, TP-004, TP-005, TP-006, TP-008) `inferred`
- Given Landing files of `news_feeds`
- When `bronze.load` runs
- Then Bronze keeps every copy or replaces whole entities (declaration)
- And it behaves as described: News feeds Landing → Bronze activities. bronze.load load.py → bronze.news_items (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source news_feeds landing.archive ingestion/common/archive.py --source news_feeds (move to Archive) archive.prune ingestion/common/retention.py --source news_feeds (archive_policy.retention) News feeds bronze.load: every landed copy of every feed → bronze.news_items (headlines and links only). One row per RSS ''<item>'' or Atom ''<entry>''. Kept: title, link, guid, the outlet (from the feed's declaration in ingestion/sources/news_feeds.yaml), the feed's language and the publication time, as source text and parsed to UTC. Never kept: descriptions, article text, categories, authors, enclosures or images (docs/topics.md, "Links, not content").

Evidence: `ingestion/to_bronze/news_feeds/__init__.py`, `ingestion/to_bronze/news_feeds/load.py`.

## BR-115 nfz_contracts load (PLS-014) `inferred`
- Given Landing files of `nfz_contracts`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: NFZ contracts Landing → Bronze activities. bronze.load load.py → bronze.nfz_contracts_agreements (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source nfz_contracts landing.archive ingestion/common/archive.py --source nfz_contracts (move to Archive) archive.prune ingestion/common/retention.py --source nfz_contracts (archive_policy.retention) NFZ contracts bronze.load: newest Landing copy of every year and branch → bronze.nfz_contracts_agreements. Each Landing file is a ZIP of the exact pages of ''/agreements?year=<y>&branch=<nn>'' of the NFZ contracts API (ingestion/to_landing/nfz_contracts/). One Bronze row per agreement record: its id and every attribute as the exact JSON text (numbers as published, null as SQL NULL), with the page member and the record's position.

Evidence: `ingestion/to_bronze/nfz_contracts/__init__.py`, `ingestion/to_bronze/nfz_contracts/load.py`.

## BR-116 nfz_pharmacy_refunds load (PLS-013) `inferred`
- Given Landing files of `nfz_pharmacy_refunds`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: NFZ pharmacy refunds Landing → Bronze activities. bronze.load load.py → bronze.nfz_ra_monthly_provisions (one Parquet file per Landing file, i.e. per page) bronze.verify ingestion/common/lineage.py --source nfz_pharmacy_refunds landing.archive ingestion/common/archive.py --source nfz_pharmacy_refunds (move to Archive) archive.prune ingestion/common/retention.py --source nfz_pharmacy_refunds (archive_policy.retention)

Evidence: `ingestion/to_bronze/nfz_pharmacy_refunds/__init__.py`.

## BR-117 nfz_services load (PLS-012) `inferred`
- Given Landing files of `nfz_services`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: NFZ statistics API, services (JGP) Landing → Bronze activities. bronze.load load.py → bronze.nfz_services_benefits, bronze.nfz_services_basic_data (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source nfz_services landing.archive ingestion/common/archive.py --source nfz_services (move to Archive) archive.prune ingestion/common/retention.py --source nfz_services (archive_policy.retention)

Evidence: `ingestion/to_bronze/nfz_services/__init__.py`.

## BR-118 nfz_waiting_times load (PLS-015) `inferred`
- Given Landing files of `nfz_waiting_times`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: NFZ waiting times Landing → Bronze activities. bronze.load load.py → bronze.nfz_waiting_times_queues (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source nfz_waiting_times landing.archive ingestion/common/archive.py --source nfz_waiting_times (move to Archive) archive.prune ingestion/common/retention.py --source nfz_waiting_times (archive_policy.retention)

Evidence: `ingestion/to_bronze/nfz_waiting_times/__init__.py`.

## BR-119 nid_monuments load (PLS-026) `inferred`
- Given Landing files of `nid_monuments`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: NID register of immovable monuments: Landing → Bronze activities (register PLS-026). bronze.load load.py → bronze.nid_monuments_items (one row per item of each PDF list, newest copy per list); rejections → bronze.nid_monuments_rejected_files bronze.verify ingestion/common/lineage.py --source nid_monuments landing.archive ingestion/common/archive.py --source nid_monuments (move to Archive) archive.prune ingestion/common/retention.py --source nid_monuments (archive_policy.retention)

Evidence: `ingestion/to_bronze/nid_monuments/__init__.py`.

## BR-120 oecd load (GL-003) `inferred`
- Given Landing files of `oecd`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: OECD Landing → Bronze activities. bronze.load load.py → bronze.oecd_observations (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source oecd landing.archive ingestion/common/archive.py --source oecd (move to Archive) archive.prune ingestion/common/retention.py --source oecd (archive_policy.retention) OECD bronze.load: newest Landing copy of every declared SDMX CSV selection → bronze.oecd_observations. One row per observation as published (''format=csvfile'': DATAFLOW, the dimension columns, TIME_PERIOD, OBS_VALUE, then the attribute columns).

Evidence: `ingestion/to_bronze/oecd/__init__.py`, `ingestion/to_bronze/oecd/load.py`.

## BR-121 openalex load (CD-028) `inferred`
- Given Landing files of `openalex`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: OpenAlex Landing → Bronze activities (register CD-028). bronze.load load.py → bronze.openalex_works_counts, bronze.openalex_institutions (a Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source openalex landing.archive ingestion/common/archive.py --source openalex (move to Archive) archive.prune ingestion/common/retention.py --source openalex (archive_policy.retention)

Evidence: `ingestion/to_bronze/openalex/__init__.py`.

## BR-122 opendata_org load (EX-005) `inferred`
- Given Landing files of `opendata_org`
- When `bronze.load` runs
- Then Bronze keeps every copy or replaces whole entities (declaration)
- And it behaves as described: OpenData.org Landing → Bronze → Silver activities (design #875). bronze.load entities.py: per member file of the newest snapshot ZIP → bronze.opendata_records and silver.opendata_organizations / _people / _locations (warehouse/entity/) bronze.verify entities.verify: members of the newest snapshot in Bronze and Silver landing.archive ingestion/common/archive.py --source opendata_org (move to Archive) archive.prune ingestion/common/retention.py --source opendata_org (archive_policy.retention)

Evidence: `ingestion/to_bronze/opendata_org/__init__.py`.

## BR-123 osm_poland load (CD-027) `inferred`
- Given Landing files of `osm_poland`
- When `bronze.load` runs
- Then Bronze keeps every copy or replaces whole entities (declaration)
- And it behaves as described: OpenStreetMap Poland (CD-027) Landing → Bronze activities. bronze.load load.py → bronze.osm_poland_tag_counts (one file per Landing file, a row per kind x key x value) bronze.verify ingestion/common/lineage.py --source osm_poland landing.archive ingestion/common/archive.py --source osm_poland (move to Archive) archive.prune ingestion/common/retention.py --source osm_poland (archive_policy.retention)

Evidence: `ingestion/to_bronze/osm_poland/__init__.py`.

## BR-124 otomoto load (CD-034) `inferred`
- Given Landing files of `otomoto`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: OTOMOTO Insights Landing → Bronze activities (register CD-034, #3264). bronze.load load.py → bronze.otomoto_cells (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source otomoto landing.archive ingestion/common/archive.py --source otomoto (move to Archive) archive.prune ingestion/common/retention.py --source otomoto (archive_policy.retention) OTOMOTO Insights bronze.load: newest Landing copy of every edition → bronze.otomoto_cells. A Landing copy (ingestion/to_landing/otomoto/) is the JSON object of the edition's Infogram page (''window.infographicData''). The report is a dashboard of tabs: ''elements.content.content.blockOrder'' lists the tabs in order, ''blocks[<tab>].entities'' the elements of a tab, ''entities[<id>]'' each element.

Evidence: `ingestion/to_bronze/otomoto/__init__.py`, `ingestion/to_bronze/otomoto/load.py`.

## BR-125 owid load (CD-031) `inferred`
- Given Landing files of `owid`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: Our World in Data (CD-031) Landing → Bronze activities. bronze.load load.py → bronze.owid_values (chart CSV files), bronze.owid_charts (metadata.json files) bronze.verify ingestion/common/lineage.py --source owid landing.archive ingestion/common/archive.py --source owid (move to Archive) archive.prune ingestion/common/retention.py --source owid (archive_policy.retention) Our World in Data bronze.load: newest Landing copy of each declared chart file → Bronze. Chart CSV (''<slug>.csv?csvType=full&useColumnShortNames=true''): columns entity, code, year, then the chart's value and attribute columns by short name.

Evidence: `ingestion/to_bronze/owid/__init__.py`, `ingestion/to_bronze/owid/load.py`.

## BR-126 pig_boreholes load (PL-ENV-014) `inferred`
- Given Landing files of `pig_boreholes`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: PIG-PIB CBDG boreholes Landing → Bronze activities (register PL-ENV-014). Landing is ingestion/to_landing/pig_boreholes/ (the WFS layer in GEOJSON pages). bronze.load load.py → bronze.pig_boreholes_features (one Parquet file per Landing page); rejections → bronze.pig_boreholes_rejected_files bronze.verify ingestion/common/lineage.py --source pig_boreholes landing.archive ingestion/common/archive.py --source pig_boreholes (move to Archive) archive.prune ingestion/common/retention.py --source pig_boreholes (archive_policy.retention)

Evidence: `ingestion/to_bronze/pig_boreholes/__init__.py`.

## BR-127 pig_midas load (PL-ENV-015) `inferred`
- Given Landing files of `pig_midas`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: PIG-PIB MIDAS Landing → Bronze activities (register PL-ENV-015). Landing is the shared bulk_file pattern (one WFS GetFeature response per layer). bronze.load load.py → bronze.pig_midas_features (one Parquet file per Landing file); rejections → bronze.pig_midas_rejected_files bronze.verify ingestion/common/lineage.py --source pig_midas landing.archive ingestion/common/archive.py --source pig_midas (move to Archive) archive.prune ingestion/common/retention.py --source pig_midas (archive_policy.retention)

Evidence: `ingestion/to_bronze/pig_midas/__init__.py`.

## BR-128 pkw load (PLG-029) `inferred`
- Given Landing files of `pkw`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: PKW election results: Landing → Bronze activities (register PLG-029). Landing is the shared bulk_file pattern (ingestion/sources/pkw.yaml). bronze.load load.py → bronze.pkw_cells (one row per non-empty cell of each newest Landing file) bronze.verify ingestion/common/lineage.py --source pkw landing.archive ingestion/common/archive.py --source pkw (move to Archive) archive.prune ingestion/common/retention.py --source pkw (archive_policy.retention)

Evidence: `ingestion/to_bronze/pkw/__init__.py`.

## BR-129 policja_statistics load (PLG-033) `inferred`
- Given Landing files of `policja_statistics`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: policja_statistics Landing → Bronze activities. bronze.load load.py → bronze.policja_statistics_cells (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source policja_statistics landing.archive ingestion/common/archive.py --source policja_statistics (move to Archive) archive.prune ingestion/common/retention.py --source policja_statistics (archive_policy.retention)

Evidence: `ingestion/to_bronze/policja_statistics/__init__.py`.

## BR-130 pse_reports load (PL-ENV-019) `inferred`
- Given Landing files of `pse_reports`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: PSE Reports API v2 Landing → Bronze activities. bronze.load load.py → bronze.pse_reports_rce_pln and bronze.pse_reports_his_wlk_cal (one Parquet file per Landing file, one row per 15-minute period, values as published text) bronze.verify ingestion/common/lineage.py --source pse_reports landing.archive ingestion/common/archive.py --source pse_reports (move to Archive) archive.prune ingestion/common/retention.py --source pse_reports (archive_policy.retention)

Evidence: `ingestion/to_bronze/pse_reports/__init__.py`.

## BR-131 pzh_epimeld load (PLS-019) `inferred`
- Given Landing files of `pzh_epimeld`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: NIZP PZH-PIB EPIMELD annual bulletins: Landing → Bronze activities (register PLS-019). bronze.load load.py → bronze.pzh_epimeld_rows (one row per printed row of the voivodeship tables, PDF text layer) bronze.verify ingestion/common/lineage.py --source pzh_epimeld landing.archive ingestion/common/archive.py --source pzh_epimeld (move to Archive) archive.prune ingestion/common/retention.py --source pzh_epimeld (archive_policy.retention)

Evidence: `ingestion/to_bronze/pzh_epimeld/__init__.py`.

## BR-132 radon load (PLS-023) `inferred`
- Given Landing files of `radon`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: RAD-on Landing → Bronze activities. bronze.load load.py → bronze.radon_institutions, bronze.radon_courses (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source radon landing.archive ingestion/common/archive.py --source radon (move to Archive) archive.prune ingestion/common/retention.py --source radon (archive_policy.retention) RAD-on bronze.load: newest Landing copy of each resource → bronze.radon_institutions, bronze.radon_courses. Each Landing file holds one JSON line per record, already reduced to the resource's allowlist (ingestion/to_landing/radon/extract.py). One Bronze row per line, every value as source text; the nested lists (''disciplines'', ''courseInstances'') as JSON text. DuckDB reads the lines (no per-cell Python).

Evidence: `ingestion/to_bronze/radon/__init__.py`, `ingestion/to_bronze/radon/load.py`.

## BR-133 release_calendars load (TP-010, TP-011, TP-014) `inferred`
- Given Landing files of `release_calendars`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: Release calendars Landing → Bronze activities. bronze.load load.py → bronze.release_calendar_items (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source release_calendars landing.archive ingestion/common/archive.py --source release_calendars (move to Archive) archive.prune ingestion/common/retention.py --source release_calendars (archive_policy.retention)

Evidence: `ingestion/to_bronze/release_calendars/__init__.py`.

## BR-134 rpwdl load (PLS-020) `inferred`
- Given Landing files of `rpwdl`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: RPWDL Landing → Bronze activities (register PLS-020). bronze.load load.py → bronze.rpwdl_providers, _establishments, _units, _cells, _practices (one Parquet file per Landing file and table; allowlisted columns only) bronze.verify ingestion/common/lineage.py --source rpwdl landing.archive ingestion/common/archive.py --source rpwdl (move to Archive) archive.prune ingestion/common/retention.py --source rpwdl (archive_policy.retention)

Evidence: `ingestion/to_bronze/rpwdl/__init__.py`.

## BR-135 rspo load (PLS-021) `inferred`
- Given Landing files of `rspo`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: RSPO school lists: Landing → Bronze activities (register PLS-021). Landing is ingestion/to_landing/rspo/ (the yearly lists of dane.gov.pl dataset 839, through the bulk_file pattern). bronze.load load.py → bronze.rspo_institutions (one Parquet file per Landing file, allowlisted columns); rejections → bronze.rspo_rejected_files bronze.verify ingestion/common/lineage.py --source rspo landing.archive ingestion/common/archive.py --source rspo (move to Archive) archive.prune ingestion/common/retention.py --source rspo (archive_policy.retention)

Evidence: `ingestion/to_bronze/rspo/__init__.py`.

## BR-136 sdds_calendar load (TP-012, TP-013) `inferred`
- Given Landing files of `sdds_calendar`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: SDDS advance release calendar: Landing → Bronze activities (register TP-012, TP-013). bronze.load newest copy of every landed calendar (entity calendar_<year>) → bronze.sdds_calendar_cells, one row per non-empty cell (ingestion/common/xlsx_cells.py), through ingestion/common/bulk_bronze.py, after the layout guard below; a workbook that fails it → bronze.sdds_calendar_rejected_files with the reason bronze.verify ingestion/common/lineage.py --source sdds_calendar landing.archive ingestion/common/archive.py --source sdds_calendar (move to Archive) archive.prune ingestion/common/retention.py --source sdds_calendar (archive_policy.retention) Layout (Dev probe 45963679231, the 2026 workbook of 25 Nov 2026): sheet "Spis tablic" with the title "SDDS Kalendarz Upowszechniania Danych w <year> r." in B1, then one sheet per table named after its sector.

Evidence: `ingestion/to_bronze/sdds_calendar/__init__.py`.

## BR-137 sejm load (PLG-024) `inferred`
- Given Landing files of `sejm`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: Sejm API (register PLG-024) Landing → Bronze activities. bronze.load load.py → bronze.sejm_terms, sejm_proceedings, sejm_voting_days, sejm_votings, sejm_prints, sejm_mps (one Parquet file per Landing file; rejections in bronze.sejm_rejected_files) bronze.verify ingestion/common/lineage.py --source sejm landing.archive ingestion/common/archive.py --source sejm (move to Archive) archive.prune ingestion/common/retention.py --source sejm (archive_policy.retention)

Evidence: `ingestion/to_bronze/sejm/__init__.py`.

## BR-138 senat load (PLG-025) `inferred`
- Given Landing files of `senat`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: Senate (register PLG-025) Landing → Bronze activities. bronze.load load.py → bronze.senat_sittings, senat_day_votes, senat_vote_results, senat_senators, senat_clubs (one Parquet file per Landing file; rejections in bronze.senat_rejected_files) bronze.verify ingestion/common/lineage.py --source senat landing.archive ingestion/common/archive.py --source senat (move to Archive) archive.prune ingestion/common/retention.py --source senat (archive_policy.retention)

Evidence: `ingestion/to_bronze/senat/__init__.py`.

## BR-139 sw_statistics load (PLG-032) `inferred`
- Given Landing files of `sw_statistics`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: Prison Service statistics: Landing → Bronze activities (register PLG-032). bronze.load newest copy of every landed monthly workbook → bronze.sw_statistics_cells (one row per non-empty cell, ingestion/common/xlsx_cells.py through ingestion/common/gus_publications.py; partitioned by entity = report month); a file that is no XLSX workbook → bronze.sw_statistics_rejected_files bronze.verify ingestion/common/lineage.py --source sw_statistics landing.archive ingestion/common/archive.py --source sw_statistics (move to Archive) archive.prune ingestion/common/retention.py --source sw_statistics (archive_policy.retention) Empty cells are not rows and error cells keep their Excel text, so neither can become 0 in Silver.

Evidence: `ingestion/to_bronze/sw_statistics/__init__.py`.

## BR-140 ted_notices load (PLG-023) `inferred`
- Given Landing files of `ted_notices`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: TED notices (Poland) Landing → Bronze activities. bronze.load load.py → bronze.ted_notices (one Parquet file per Landing file, one row per notice) bronze.verify ingestion/common/lineage.py --source ted_notices landing.archive ingestion/common/archive.py --source ted_notices (move to Archive) archive.prune ingestion/common/retention.py --source ted_notices (archive_policy.retention)

Evidence: `ingestion/to_bronze/ted_notices/__init__.py`.

## BR-141 ulc_airports load (PL-ENV-026) `inferred`
- Given Landing files of `ulc_airports`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: ULC airport traffic statistics: Landing → Bronze activities (register PL-ENV-026). bronze.load load.py → bronze.ulc_airports_rows (one row per printed table row, PDF text layer) bronze.verify ingestion/common/lineage.py --source ulc_airports landing.archive ingestion/common/archive.py --source ulc_airports (move to Archive) archive.prune ingestion/common/retention.py --source ulc_airports (archive_policy.retention)

Evidence: `ingestion/to_bronze/ulc_airports/__init__.py`.

## BR-142 un_sdg load (GL-018) `inferred`
- Given Landing files of `un_sdg`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: UN Global SDG Indicators Database Landing → Bronze activities. bronze.load load.py → bronze.un_sdg_observations (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source un_sdg landing.archive ingestion/common/archive.py --source un_sdg (move to Archive) archive.prune ingestion/common/retention.py --source un_sdg (archive_policy.retention) UN Global SDG Indicators Database bronze.load: newest Landing copy of the release ZIP → bronze.un_sdg_observations. The ZIP (register GL-018, <release>_AllData_After_<date>_CSV.zip from the database archive page) holds one CSV: one row per series record × indicator it is listed under, every area, year and disaggregation of the release.

Evidence: `ingestion/to_bronze/un_sdg/__init__.py`, `ingestion/to_bronze/un_sdg/load.py`.

## BR-143 un_wpp load (GL-039) `inferred`
- Given Landing files of `un_wpp`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: UN World Population Prospects Landing → Bronze activities. bronze.load load.py → bronze.un_wpp_rows (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source un_wpp landing.archive ingestion/common/archive.py --source un_wpp (move to Archive) archive.prune ingestion/common/retention.py --source un_wpp (archive_policy.retention) UN WPP bronze.load: newest Landing copy of every declared CSV (gzip) → bronze.un_wpp_rows. Generic CSV rows as published: one header row per file (''source_row_number'' 1, ''field_names'' = the header, comma-separated, ''field_values'' null) and one row per data row (''field_values'' = the row's values, ''|''-separated, ''field_names'' null, so the header is stored once per file, not on 1.76 million rows). A revision that adds or reorders columns still loads; Silver joins each row to its file's header and picks fields by name.

Evidence: `ingestion/to_bronze/un_wpp/__init__.py`, `ingestion/to_bronze/un_wpp/load.py`.

## BR-144 unctad load (GL-021) `inferred`
- Given Landing files of `unctad`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: UNCTAD Data Hub Landing → Bronze activities. bronze.load load.py → bronze.unctad_rows (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source unctad landing.archive ingestion/common/archive.py --source unctad (move to Archive) archive.prune ingestion/common/retention.py --source unctad (archive_policy.retention) UNCTAD bronze.load: newest Landing copy of every declared Data Hub table (7z of one CSV) → bronze.unctad_rows. Generic CSV rows, one per data row of the table's CSV as published: ''field_names'' holds the header and ''field_values'' the row's values, both ''|''-separated (UNCTAD column names contain commas, e.g. "Growth rate, year-on-year"), so a table that adds or reorders columns still loads; Silver picks fields by name. Values stay source text. The 7z archive is extracted with the runner's 7-Zip tool (the Landing check uses the same tool).

Evidence: `ingestion/to_bronze/unctad/__init__.py`, `ingestion/to_bronze/unctad/load.py`.

## BR-145 undata load (GL-017) `inferred`
- Given Landing files of `undata`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: UNdata Landing → Bronze activities. bronze.load load.py → bronze.undata_syb_values (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source undata landing.archive ingestion/common/archive.py --source undata (move to Archive) archive.prune ingestion/common/retention.py --source undata (archive_policy.retention) UNdata bronze.load: newest Landing copy of every Statistical Yearbook table → bronze.undata_syb_values. The UN Statistical Yearbook (SYB) tables on data.un.org are CSV files with a title line (table code and title, e.g. ''T02,"Population, density and surface area"''), the header ''Region/Country/Area,,Year,Series,Value,Footnotes,Source'' and one row per area, year and series.

Evidence: `ingestion/to_bronze/undata/__init__.py`, `ingestion/to_bronze/undata/load.py`.

## BR-146 undp_hdr load (GL-028) `inferred`
- Given Landing files of `undp_hdr`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: UNDP HDR Landing → Bronze activities. bronze.load load.py → bronze.undp_hdr_values (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source undp_hdr landing.archive ingestion/common/archive.py --source undp_hdr (move to Archive) archive.prune ingestion/common/retention.py --source undp_hdr (archive_policy.retention) UNDP HDR bronze.load: newest Landing copy of the composite indices time series → bronze.undp_hdr_values. The Human Development Data Center publishes one wide CSV per report (''HDR25_Composite_indices_complete_ time_series.csv''): the id columns iso3, country, hdicode, region, then one column per index component and year (''hdi_1990'' … ''hdi_2023'', ''le_2023'', ''gii_rank_2023'' …). Bronze keeps every cell as published, one row per country row × value column (empty cells skipped): the id columns, the source column name and the value as text.

Evidence: `ingestion/to_bronze/undp_hdr/__init__.py`, `ingestion/to_bronze/undp_hdr/load.py`.

## BR-147 unece load (GL-038) `inferred`
- Given Landing files of `unece`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: UNECE Landing → Bronze activities. bronze.load load.py → bronze.unece_observations and bronze.unece_codes (one Parquet file per Landing file each) bronze.verify ingestion/common/lineage.py --source unece landing.archive ingestion/common/archive.py --source unece (move to Archive) archive.prune ingestion/common/retention.py --source unece (archive_policy.retention) UNECE bronze.load: newest Landing copy of every table (JSON-stat 2.0) → bronze.unece_observations, unece_codes. Observations use the generic SDMX Bronze format of the OECD onboarding (bronze.oecd_observations): one row per cell with a value, ''dataflow'' = the table title, ''series_dimensions'' / ''series_key'' the non-time variable codes and value codes (comma- and ''|''-separated: PXWeb value codes contain dots, e.g.

Evidence: `ingestion/to_bronze/unece/__init__.py`, `ingestion/to_bronze/unece/load.py`.

## BR-148 unesco_uis load (GL-026) `inferred`
- Given Landing files of `unesco_uis`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: UNESCO UIS Landing → Bronze activities. bronze.load load.py → bronze.unesco_uis_observations (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source unesco_uis landing.archive ingestion/common/archive.py --source unesco_uis (move to Archive) archive.prune ingestion/common/retention.py --source unesco_uis (archive_policy.retention) UNESCO UIS bronze.load: newest Landing copy of every declared Data API selection → bronze.unesco_uis_observations. Each file is the JSON response of ''/api/public/data/indicators?indicator=<code>[&indicator=...]'': ''{"hints": [...], "records": [{"indicatorId", "geoUnit", "year", "value", "magnitude", "qualifier"}, ...]}''. One row per record, every value as text (numbers as JSON prints them). DuckDB reads the JSON (no per-cell Python).

Evidence: `ingestion/to_bronze/unesco_uis/__init__.py`, `ingestion/to_bronze/unesco_uis/load.py`.

## BR-149 unhcr load (GL-029) `inferred`
- Given Landing files of `unhcr`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: UNHCR Refugee Statistics Landing → Bronze activities. bronze.load load.py → bronze.unhcr_population (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source unhcr landing.archive ingestion/common/archive.py --source unhcr (move to Archive) archive.prune ingestion/common/retention.py --source unhcr (archive_policy.retention) UNHCR bronze.load: newest Landing copy of every declared API selection → bronze.unhcr_population. Each file is one JSON response of the Refugee Statistics API ''/population/v1/population/'' for one fixed selection (ingestion/sources/unhcr.yaml): ''{"page", "maxPages", "total", "items": [{"year", "coo_id", "coo_name", "coo", "coo_iso", "coa_id", "coa_name", "coa", "coa_iso", "refugees", ...}, ...]}''. One row per item, every value as the text the API sends (numbers as JSON prints them, "-" kept).

Evidence: `ingestion/to_bronze/unhcr/__init__.py`, `ingestion/to_bronze/unhcr/load.py`.

## BR-150 uokik_decisions load (PLG-020, PLG-021) `inferred`
- Given Landing files of `uokik_decisions`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: UOKiK decisions Landing → Bronze activities (Landing: the shared bulk_file pattern, manual drop D43, O48). bronze.load load.py → bronze.uokik_decisions_entries (one Parquet file per Landing file, one row per view entry) bronze.verify ingestion/common/lineage.py --source uokik_decisions landing.archive ingestion/common/archive.py --source uokik_decisions (move to Archive) archive.prune ingestion/common/retention.py --source uokik_decisions (archive_policy.retention)

Evidence: `ingestion/to_bronze/uokik_decisions/__init__.py`.

## BR-151 uprp_statistics load (EX-001) `inferred`
- Given Landing files of `uprp_statistics`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: UPRP industrial-property statistics: Landing → Bronze activities (register EX-001). bronze.load newest copy of every landed annual report → bronze.uprp_statistics_cells (one row per cell of the nine statistics tables read, with its guard); a file that is no readable PDF or holds none of the tables is rejected, with the reason, into bronze.uprp_statistics_rejected_files bronze.verify ingestion/common/lineage.py --source uprp_statistics landing.archive ingestion/common/archive.py --source uprp_statistics (move to Archive) archive.prune ingestion/common/retention.py --source uprp_statistics (archive_policy.retention) The Polish annual reports since 2019 end with a statistics section of numbered tables, each over the five years up to the report's year ("Procedura Krajowe/zagraniczne 2020 2021 2022 2023 2024").

Evidence: `ingestion/to_bronze/uprp_statistics/__init__.py`.

## BR-152 ure_prices load (PL-ENV-020) `inferred`
- Given Landing files of `ure_prices`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: ure_prices Landing → Bronze activities. bronze.load load.py → bronze.ure_prices_cells (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source ure_prices landing.archive ingestion/common/archive.py --source ure_prices (move to Archive) archive.prune ingestion/common/retention.py --source ure_prices (archive_policy.retention) ure_prices bronze.load: newest Landing copy of each indicator page → bronze.ure_prices_cells. One row per data cell of the page's HTML tables (row label = the year, the column's header text resolved through rowspan/colspan, the cell text as shown), with the page's "Data modyfikacji" and "Data publikacji". Every page has a known layout in ''LAYOUTS'': the number of tables and, per table, the exact column headers.

Evidence: `ingestion/to_bronze/ure_prices/__init__.py`, `ingestion/to_bronze/ure_prices/load.py`.

## BR-153 uzp_bzp load (PLG-022) `inferred`
- Given Landing files of `uzp_bzp`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: e-Zamówienia BZP Landing → Bronze activities. bronze.load load.py → bronze.uzp_bzp_notices (one Parquet file per Landing file, one row per notice) bronze.verify ingestion/common/lineage.py --source uzp_bzp landing.archive ingestion/common/archive.py --source uzp_bzp (move to Archive) archive.prune ingestion/common/retention.py --source uzp_bzp (archive_policy.retention) e-Zamówienia BZP bronze.load: newest Landing copy of every (notice type, publication day) entity → bronze.uzp_bzp_notices. Each Landing file is the reduced answer of the BZP read API for one notice type on one UTC publication day (ingestion/to_landing/uzp_bzp/): ''{notice_type, publication_day, stats_count, notices: [...]}''.

Evidence: `ingestion/to_bronze/uzp_bzp/__init__.py`, `ingestion/to_bronze/uzp_bzp/load.py`.

## BR-154 who load (GL-025) `inferred`
- Given Landing files of `who`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: WHO data.who.int Landing → Bronze activities. bronze.load load.py → bronze.who_observations (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source who landing.archive ingestion/common/archive.py --source who (move to Archive) archive.prune ingestion/common/retention.py --source who (archive_policy.retention) WHO data.who.int bronze.load: newest Landing copy of every declared indicator CSV → bronze.who_observations. Each file is the "Download" CSV of one data.who.int indicator (''<uid>_ALL_LATEST.csv'') with the columns IND_ID, IND_CODE, IND_UUID, IND_PER_CODE, DIM_TIME, DIM_TIME_TYPE, DIM_GEO_CODE_M49, DIM_GEO_CODE_TYPE, DIM_PUBLISH_STATE_CODE, IND_NAME, GEO_NAME_SHORT, DIM_SEX, AMOUNT_N, AMOUNT_NL, AMOUNT_NU. One row per published row, every value as source text, column names lower-cased. DuckDB reads the CSV (no per-cell Python).

Evidence: `ingestion/to_bronze/who/__init__.py`, `ingestion/to_bronze/who/load.py`.

## BR-155 wikidata load (CD-026) `inferred`
- Given Landing files of `wikidata`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: Wikidata Landing → Bronze activities. bronze.load load.py → bronze.wikidata_bindings (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source wikidata landing.archive ingestion/common/archive.py --source wikidata (move to Archive) archive.prune ingestion/common/retention.py --source wikidata (archive_policy.retention) Wikidata bronze.load: newest Landing copy of every SPARQL selection → bronze.wikidata_bindings. Each file is a SPARQL 1.1 JSON result (''{"head": {"vars": [...]}, "results": {"bindings": [...]}}'') of one query in ingestion/to_landing/wikidata/queries.rq. One row per binding (solution), every variable's ''value'' as source text (full entity, statement and rank URIs as published; variables a solution does not bind are null). DuckDB reads the JSON (no per-cell Python).

Evidence: `ingestion/to_bronze/wikidata/__init__.py`, `ingestion/to_bronze/wikidata/load.py`.

## BR-156 wikimedia_pageviews load (CD-025) `inferred`
- Given Landing files of `wikimedia_pageviews`
- When `bronze.load` runs
- Then Bronze keeps every copy or replaces whole entities (declaration)
- And it behaves as described: Wikimedia pageviews Landing → Bronze activities. bronze.load load.py → bronze.wiki_pageviews (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source wikimedia_pageviews landing.archive ingestion/common/archive.py --source wikimedia_pageviews (move to Archive) archive.prune ingestion/common/retention.py --source wikimedia_pageviews (archive_policy.retention)

Evidence: `ingestion/to_bronze/wikimedia_pageviews/__init__.py`.

## BR-157 wipo_ip_stats load (GL-032) `inferred`
- Given Landing files of `wipo_ip_stats`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: WIPO IP Statistics Landing → Bronze activities (register GL-032). Landing is the shared bulk_file pattern (one ZIP per right, found on the IP statistics page). bronze.load load.py → bronze.wipo_ip_stats_counts (one Parquet file per Landing file); rejections → bronze.wipo_ip_stats_rejected_files bronze.verify ingestion/common/lineage.py --source wipo_ip_stats landing.archive ingestion/common/archive.py --source wipo_ip_stats (move to Archive) archive.prune ingestion/common/retention.py --source wipo_ip_stats (archive_policy.retention)

Evidence: `ingestion/to_bronze/wipo_ip_stats/__init__.py`.

## BR-158 wody_polskie_apgw load (PL-ENV-013) `inferred`
- Given Landing files of `wody_polskie_apgw`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: Wody Polskie aPGW planning geodatabase: Landing → Bronze activities (register PL-ENV-013, #3313). Landing is ingestion/to_landing/wody_polskie_apgw/ (the plan-cycle File Geodatabase ZIP of dane.gov.pl dataset 599). bronze.load load.py → bronze.wody_polskie_apgw_attributes (one Parquet file per Landing file); rejections → bronze.wody_polskie_apgw_rejected_files bronze.verify ingestion/common/lineage.py --source wody_polskie_apgw landing.archive ingestion/common/archive.py --source wody_polskie_apgw (move to Archive) archive.prune ingestion/common/retention.py --source wody_polskie_apgw (archive_policy.retention)

Evidence: `ingestion/to_bronze/wody_polskie_apgw/__init__.py`.

## BR-159 world_bank_edstats load (GL-004) `inferred`
- Given Landing files of `world_bank_edstats`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: World Bank EdStats (PISA) Landing → Bronze activities. bronze.load load.py → bronze.edstats_observations (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source world_bank_edstats landing.archive ingestion/common/archive.py --source world_bank_edstats (move to Archive) archive.prune ingestion/common/retention.py --source world_bank_edstats (archive_policy.retention)

Evidence: `ingestion/to_bronze/world_bank_edstats/__init__.py`.

## BR-160 world_bank_es load (GL-010) `inferred`
- Given Landing files of `world_bank_es`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: World Bank Enterprise Surveys Landing → Bronze activities. bronze.load load.py → bronze.world_bank_es_observations (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source world_bank_es landing.archive ingestion/common/archive.py --source world_bank_es (move to Archive) archive.prune ingestion/common/retention.py --source world_bank_es (archive_policy.retention)

Evidence: `ingestion/to_bronze/world_bank_es/__init__.py`.

## BR-161 world_bank_findex load (GL-009) `inferred`
- Given Landing files of `world_bank_findex`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: World Bank FINDEX Landing → Bronze activities. bronze.load load.py → bronze.findex_observations (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source world_bank_findex landing.archive ingestion/common/archive.py --source world_bank_findex (move to Archive) archive.prune ingestion/common/retention.py --source world_bank_findex (archive_policy.retention)

Evidence: `ingestion/to_bronze/world_bank_findex/__init__.py`.

## BR-162 world_bank_gem load (GL-006) `inferred`
- Given Landing files of `world_bank_gem`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: World Bank GEM Landing → Bronze activities. bronze.load load.py → bronze.gem_observations (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source world_bank_gem landing.archive ingestion/common/archive.py --source world_bank_gem (move to Archive) archive.prune ingestion/common/retention.py --source world_bank_gem (archive_policy.retention) World Bank GEM bronze.load: newest Landing copy of every series × country group → bronze.gem_observations. Each Landing file is the World Bank API v2 answer for one Global Economic Monitor series (source 15) for one group of economies and every period (ingestion/to_landing/world_bank_gem/, #2904). One Bronze row per record with a value: the codes and labels of its three concepts (Country, Series, Time) and the value as the exact JSON number text. Records with a null value are absent observations and are not stored.

Evidence: `ingestion/to_bronze/world_bank_gem/__init__.py`, `ingestion/to_bronze/world_bank_gem/load.py`.

## BR-163 world_bank_icp load (GL-011) `inferred`
- Given Landing files of `world_bank_icp`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: World Bank ICP Landing → Bronze activities. bronze.load load.py → bronze.icp_observations (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source world_bank_icp landing.archive ingestion/common/archive.py --source world_bank_icp (move to Archive) archive.prune ingestion/common/retention.py --source world_bank_icp (archive_policy.retention) World Bank ICP bronze.load: newest Landing copy of every series page → bronze.icp_observations. Each Landing file is one page of the World Bank API v2 answer for one ICP 2021 series (source 90) for every economy, classification and year (ingestion/to_landing/world_bank_icp/). One Bronze row per record with a value: the codes and labels of its four concepts (Country, Classification, Series, Time) and the value as the exact JSON number text. Records with a null value are absent observations and are not stored.

Evidence: `ingestion/to_bronze/world_bank_icp/__init__.py`, `ingestion/to_bronze/world_bank_icp/load.py`.

## BR-164 world_bank_ids load (GL-007) `inferred`
- Given Landing files of `world_bank_ids`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: World Bank IDS Landing → Bronze activities. bronze.load load.py → bronze.ids_observations, bronze.ids_metadata (ingestion/common/databank_bronze.py) bronze.verify ingestion/common/lineage.py --source world_bank_ids landing.archive ingestion/common/archive.py --source world_bank_ids (move to Archive) archive.prune ingestion/common/retention.py --source world_bank_ids (archive_policy.retention)

Evidence: `ingestion/to_bronze/world_bank_ids/__init__.py`.

## BR-165 world_bank_wdi load (GL-005) `inferred`
- Given Landing files of `world_bank_wdi`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: World Bank WDI Landing → Bronze activities. bronze.load load.py → bronze.wdi_bulk_observations, bronze.wdi_bulk_metadata bronze.verify ingestion/common/lineage.py --source world_bank_wdi landing.archive ingestion/common/archive.py --source world_bank_wdi (move to Archive) archive.prune ingestion/common/retention.py --source world_bank_wdi (archive_policy.retention) World Bank WDI bronze.load: newest Landing archive → Bronze. From the WDI CSV ZIP (members identified by their headers, not by name): bronze.wdi_bulk_observations the observation file (wide: one column per year) as one row per country × indicator × year with a value; empty cells are absent observations and are not stored. Values as text.

Evidence: `ingestion/to_bronze/world_bank_wdi/__init__.py`, `ingestion/to_bronze/world_bank_wdi/load.py`.

## BR-166 world_bank_wgi load (GL-008) `inferred`
- Given Landing files of `world_bank_wgi`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: World Bank WGI Landing → Bronze activities. bronze.load load.py → bronze.wgi_observations, bronze.wgi_metadata (ingestion/common/databank_bronze.py) bronze.verify ingestion/common/lineage.py --source world_bank_wgi landing.archive ingestion/common/archive.py --source world_bank_wgi (move to Archive) archive.prune ingestion/common/retention.py --source world_bank_wgi (archive_policy.retention)

Evidence: `ingestion/to_bronze/world_bank_wgi/__init__.py`.

## BR-167 wto_stats load (GL-020) `inferred`
- Given Landing files of `wto_stats`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: WTO Stats (OECD-WTO BaTIS BPM6) Landing → Bronze activities. bronze.load load.py → bronze.wto_stats_batis and bronze.wto_stats_batis_codes (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source wto_stats landing.archive ingestion/common/archive.py --source wto_stats (move to Archive) archive.prune ingestion/common/retention.py --source wto_stats (archive_policy.retention)

Evidence: `ingestion/to_bronze/wto_stats/__init__.py`.

## BR-168 xbrl_filings load (CD-013) `inferred`
- Given Landing files of `xbrl_filings`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: filings.xbrl.org Landing → Bronze activities. bronze.load load.py → bronze.xbrl_filings_filings, bronze.xbrl_filings_facts (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source xbrl_filings landing.archive ingestion/common/archive.py --source xbrl_filings (move to Archive) archive.prune ingestion/common/retention.py --source xbrl_filings (archive_policy.retention)

Evidence: `ingestion/to_bronze/xbrl_filings/__init__.py`.

## BR-169 zus_psz load (PLS-009) `inferred`
- Given Landing files of `zus_psz`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: ZUS statistical portal Landing → Bronze activities. bronze.load load.py → bronze.zus_psz_cells (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source zus_psz landing.archive ingestion/common/archive.py --source zus_psz (move to Archive) archive.prune ingestion/common/retention.py --source zus_psz (archive_policy.retention) ZUS statistical portal bronze.load: newest Landing copy of each family × period → bronze.zus_psz_cells. One row per non-empty cell (ingestion/common/xlsx_cells.py: value as stored, sheet, row, column, number format) of each landed workbook; Silver picks the cells it models. The family's header row must be there: column A of some row starts with the family's anchor text (ingestion/to_landing/zus_psz FAMILIES, whitespace collapsed), and every cell is on one worksheet (Silver joins cells by row and column).

Evidence: `ingestion/to_bronze/zus_psz/__init__.py`, `ingestion/to_bronze/zus_psz/load.py`.

## BR-170 zus_yearbook load (PLS-010) `inferred`
- Given Landing files of `zus_yearbook`
- When `bronze.load` runs
- Then Bronze keeps only the newest version (declaration)
- And it behaves as described: ZUS social insurance yearbook Landing → Bronze activities. bronze.load load.py → bronze.zus_yearbook_lines (one Parquet file per Landing file) bronze.verify ingestion/common/lineage.py --source zus_yearbook landing.archive ingestion/common/archive.py --source zus_yearbook (move to Archive) archive.prune ingestion/common/retention.py --source zus_yearbook (archive_policy.retention)

Evidence: `ingestion/to_bronze/zus_yearbook/__init__.py`.


## BR-171 Every source describes its Bronze tables `observed`
- Given a source that loads into Bronze
- When its tables are declared in `warehouse/models/bronze/<source>.yml`
- Then the file names the Landing folder, the loader and the declaration, and says what one row of each table is

Evidence: `warehouse/models/bronze`. 360 of 379 tables have a description; 19 have none (gugik_prg, gus_teryt, nbp,
world_bank_wdi, coverage). Enforced by: nothing.

## Code paths and covering requirements

| Path | Requirements |
|---|---|
| `ingestion/common/archive.py` | BR-19, BR-08 |
| `ingestion/common/bronze_files.py` | BR-12, BR-13, BR-04, BR-05 |
| `ingestion/common/bulk_bronze.py` | BR-11, BR-02, BR-03, BR-04, BR-05 |
| `ingestion/common/catalog_budget.py` | BR-21 |
| `ingestion/common/catalog_budget.yaml` | BR-21 |
| `ingestion/common/coverage.py` | BR-17, BR-18 |
| `ingestion/common/databank_bronze.py` | BR-15 |
| `ingestion/common/entity_tables.py` | BR-14 |
| `ingestion/common/latest.py` | BR-09, BR-10 |
| `ingestion/common/lineage.py` | BR-17, BR-06, BR-07 |
| `ingestion/common/retention.py` | BR-20 |
| `ingestion/common/xlsx_cells.py` | BR-16 |
| `ingestion/to_bronze/__init__.py` | BR-01 |
| `ingestion/to_bronze/arimr_payments/__init__.py` | BR-23 |
| `ingestion/to_bronze/barometr_zawodow/__init__.py` | BR-24 |
| `ingestion/to_bronze/barometr_zawodow/load.py` | BR-24 |
| `ingestion/to_bronze/barometr_zawodow/posters.py` | BR-24 |
| `ingestion/to_bronze/bis/__init__.py` | BR-25 |
| `ingestion/to_bronze/bis/load.py` | BR-25 |
| `ingestion/to_bronze/cckp_era5/__init__.py` | BR-26 |
| `ingestion/to_bronze/cckp_era5/load.py` | BR-26 |
| `ingestion/to_bronze/ceidg/__init__.py` | BR-27 |
| `ingestion/to_bronze/ceidg/load.py` | BR-27 |
| `ingestion/to_bronze/cepik/__init__.py` | BR-28 |
| `ingestion/to_bronze/cez_ari/__init__.py` | BR-29 |
| `ingestion/to_bronze/cez_ari/load.py` | BR-29 |
| `ingestion/to_bronze/cez_care_reports/__init__.py` | BR-30 |
| `ingestion/to_bronze/cez_care_reports/load.py` | BR-30 |
| `ingestion/to_bronze/cez_open_data/__init__.py` | BR-31 |
| `ingestion/to_bronze/cez_open_data/load.py` | BR-31 |
| `ingestion/to_bronze/cez_registers/__init__.py` | BR-32 |
| `ingestion/to_bronze/cez_registers/load.py` | BR-32 |
| `ingestion/to_bronze/cie_sio/__init__.py` | BR-33 |
| `ingestion/to_bronze/companies_house/__init__.py` | BR-34 |
| `ingestion/to_bronze/companies_house/entities.py` | BR-34 |
| `ingestion/to_bronze/crossref/__init__.py` | BR-35 |
| `ingestion/to_bronze/crossref/load.py` | BR-35 |
| `ingestion/to_bronze/dane_gov_pl/__init__.py` | BR-36 |
| `ingestion/to_bronze/dane_gov_pl/load.py` | BR-36 |
| `ingestion/to_bronze/ecb/__init__.py` | BR-37 |
| `ingestion/to_bronze/ecb/load.py` | BR-37 |
| `ingestion/to_bronze/eea/__init__.py` | BR-38 |
| `ingestion/to_bronze/eea/load.py` | BR-38 |
| `ingestion/to_bronze/eli_pl/__init__.py` | BR-39 |
| `ingestion/to_bronze/eli_pl/load.py` | BR-39 |
| `ingestion/to_bronze/entsog/__init__.py` | BR-40 |
| `ingestion/to_bronze/entsog/load.py` | BR-40 |
| `ingestion/to_bronze/epo_statistics/__init__.py` | BR-41 |
| `ingestion/to_bronze/eurostat/__init__.py` | BR-42 |
| `ingestion/to_bronze/eurostat/decode.py` | BR-42 |
| `ingestion/to_bronze/eurostat/entities.py` | BR-42 |
| `ingestion/to_bronze/eurostat/structure.py` | BR-42 |
| `ingestion/to_bronze/faostat/__init__.py` | BR-43 |
| `ingestion/to_bronze/faostat/load.py` | BR-43 |
| `ingestion/to_bronze/gddkia_gpr/__init__.py` | BR-44 |
| `ingestion/to_bronze/gddkia_mop/__init__.py` | BR-45 |
| `ingestion/to_bronze/gdelt/__init__.py` | BR-46 |
| `ingestion/to_bronze/gdelt/load.py` | BR-46 |
| `ingestion/to_bronze/gdos_crfop/__init__.py` | BR-47 |
| `ingestion/to_bronze/gdos_crfop/load.py` | BR-47 |
| `ingestion/to_bronze/gios_air_quality/__init__.py` | BR-48 |
| `ingestion/to_bronze/gios_air_quality/archive.py` | BR-48 |
| `ingestion/to_bronze/gios_air_quality/archive_load.py` | BR-48 |
| `ingestion/to_bronze/gios_air_quality/entities.py` | BR-48 |
| `ingestion/to_bronze/gios_air_quality/load.py` | BR-48 |
| `ingestion/to_bronze/gios_groundwater/__init__.py` | BR-49 |
| `ingestion/to_bronze/gios_groundwater/load.py` | BR-49 |
| `ingestion/to_bronze/gios_surface_water/__init__.py` | BR-50 |
| `ingestion/to_bronze/gios_surface_water/load.py` | BR-50 |
| `ingestion/to_bronze/gis_sanitary/__init__.py` | BR-51 |
| `ingestion/to_bronze/gis_sanitary/load.py` | BR-51 |
| `ingestion/to_bronze/gis_sanitary/tables.py` | BR-51 |
| `ingestion/to_bronze/gleif/__init__.py` | BR-52 |
| `ingestion/to_bronze/gleif/entities.py` | BR-52 |
| `ingestion/to_bronze/gpw_ebi/__init__.py` | BR-53 |
| `ingestion/to_bronze/gtfs_gdansk/__init__.py` | BR-54 |
| `ingestion/to_bronze/gtfs_krakow/__init__.py` | BR-55 |
| `ingestion/to_bronze/gtfs_poznan/__init__.py` | BR-56 |
| `ingestion/to_bronze/gtfs_wroclaw/__init__.py` | BR-57 |
| `ingestion/to_bronze/gugik_bdot10k/__init__.py` | BR-58 |
| `ingestion/to_bronze/gugik_bdot10k/load.py` | BR-58 |
| `ingestion/to_bronze/gugik_egib/__init__.py` | BR-59 |
| `ingestion/to_bronze/gugik_egib/load.py` | BR-59 |
| `ingestion/to_bronze/gugik_nmt/__init__.py` | BR-60 |
| `ingestion/to_bronze/gugik_nmt/entities.py` | BR-60 |
| `ingestion/to_bronze/gugik_orto/__init__.py` | BR-61 |
| `ingestion/to_bronze/gugik_orto/entities.py` | BR-61 |
| `ingestion/to_bronze/gugik_prg/__init__.py` | BR-62 |
| `ingestion/to_bronze/gugik_prg/entities.py` | BR-62 |
| `ingestion/to_bronze/gugik_prg/load.py` | BR-62 |
| `ingestion/to_bronze/gugik_prng/__init__.py` | BR-63 |
| `ingestion/to_bronze/gugik_prng/load.py` | BR-63 |
| `ingestion/to_bronze/gunb_rwdz/__init__.py` | BR-64 |
| `ingestion/to_bronze/gunb_rwdz/entities.py` | BR-64 |
| `ingestion/to_bronze/gus_bdl/__init__.py` | BR-65 |
| `ingestion/to_bronze/gus_bdl/decode.py` | BR-65 |
| `ingestion/to_bronze/gus_bdl/entities.py` | BR-65 |
| `ingestion/to_bronze/gus_bdl/metadata.py` | BR-65 |
| `ingestion/to_bronze/gus_culture/__init__.py` | BR-66 |
| `ingestion/to_bronze/gus_culture_participation/__init__.py` | BR-67 |
| `ingestion/to_bronze/gus_dbw/__init__.py` | BR-68 |
| `ingestion/to_bronze/gus_dbw/decode.py` | BR-68 |
| `ingestion/to_bronze/gus_dbw/entities.py` | BR-68 |
| `ingestion/to_bronze/gus_exam_results/__init__.py` | BR-69 |
| `ingestion/to_bronze/gus_exam_results/load.py` | BR-69 |
| `ingestion/to_bronze/gus_health/__init__.py` | BR-70 |
| `ingestion/to_bronze/gus_nsp2021/__init__.py` | BR-71 |
| `ingestion/to_bronze/gus_psr2020/__init__.py` | BR-72 |
| `ingestion/to_bronze/gus_strateg/__init__.py` | BR-73 |
| `ingestion/to_bronze/gus_strateg/load.py` | BR-73 |
| `ingestion/to_bronze/gus_teryt/__init__.py` | BR-74 |
| `ingestion/to_bronze/gus_teryt/load.py` | BR-74 |
| `ingestion/to_bronze/gus_tourism/__init__.py` | BR-75 |
| `ingestion/to_bronze/ilostat/__init__.py` | BR-76 |
| `ingestion/to_bronze/ilostat/load.py` | BR-76 |
| `ingestion/to_bronze/imgw_api/__init__.py` | BR-77 |
| `ingestion/to_bronze/imgw_api/load.py` | BR-77 |
| `ingestion/to_bronze/imgw_archive/__init__.py` | BR-78 |
| `ingestion/to_bronze/imgw_archive/entities.py` | BR-78 |
| `ingestion/to_bronze/internet_gov_broadband/__init__.py` | BR-79 |
| `ingestion/to_bronze/internet_gov_broadband/load.py` | BR-79 |
| `ingestion/to_bronze/internet_gov_broadband/tables.py` | BR-79 |
| `ingestion/to_bronze/irena_stat/__init__.py` | BR-80 |
| `ingestion/to_bronze/irena_stat/load.py` | BR-80 |
| `ingestion/to_bronze/itu_datahub/__init__.py` | BR-81 |
| `ingestion/to_bronze/itu_datahub/load.py` | BR-81 |
| `ingestion/to_bronze/kgpsp_interventions/__init__.py` | BR-82 |
| `ingestion/to_bronze/knf_banking/__init__.py` | BR-83 |
| `ingestion/to_bronze/knf_banking/load.py` | BR-83 |
| `ingestion/to_bronze/knf_entities/__init__.py` | BR-84 |
| `ingestion/to_bronze/knf_entities/load.py` | BR-84 |
| `ingestion/to_bronze/knf_espi/__init__.py` | BR-85 |
| `ingestion/to_bronze/knf_pensions/__init__.py` | BR-86 |
| `ingestion/to_bronze/knf_pensions/load.py` | BR-86 |
| `ingestion/to_bronze/knf_warnings/__init__.py` | BR-87 |
| `ingestion/to_bronze/knf_warnings/load.py` | BR-87 |
| `ingestion/to_bronze/kowr_markets/__init__.py` | BR-88 |
| `ingestion/to_bronze/kprm_work_list/__init__.py` | BR-89 |
| `ingestion/to_bronze/kprm_work_list/load.py` | BR-89 |
| `ingestion/to_bronze/krus/__init__.py` | BR-90 |
| `ingestion/to_bronze/krus/load.py` | BR-90 |
| `ingestion/to_bronze/lasy_bdl/__init__.py` | BR-91 |
| `ingestion/to_bronze/lasy_bdl/load.py` | BR-91 |
| `ingestion/to_bronze/mf_biala_lista/__init__.py` | BR-92 |
| `ingestion/to_bronze/mf_biala_lista/decode.py` | BR-92 |
| `ingestion/to_bronze/mf_biala_lista/entities.py` | BR-92 |
| `ingestion/to_bronze/mf_jst_budgets/__init__.py` | BR-93 |
| `ingestion/to_bronze/mf_jst_budgets/load.py` | BR-93 |
| `ingestion/to_bronze/mf_public_debt/__init__.py` | BR-94 |
| `ingestion/to_bronze/mf_public_debt/load.py` | BR-94 |
| `ingestion/to_bronze/mf_state_budget/__init__.py` | BR-95 |
| `ingestion/to_bronze/mf_state_budget/load.py` | BR-95 |
| `ingestion/to_bronze/mf_treasury_debt/__init__.py` | BR-96 |
| `ingestion/to_bronze/mf_treasury_debt/load.py` | BR-96 |
| `ingestion/to_bronze/mrirw_zsrir/__init__.py` | BR-97 |
| `ingestion/to_bronze/mrirw_zsrir/load.py` | BR-97 |
| `ingestion/to_bronze/mrpips_social_assistance/__init__.py` | BR-98 |
| `ingestion/to_bronze/mrpips_unemployment/__init__.py` | BR-99 |
| `ingestion/to_bronze/mrpips_unemployment/load.py` | BR-99 |
| `ingestion/to_bronze/ms_isws/__init__.py` | BR-100 |
| `ingestion/to_bronze/ms_krs/__init__.py` | BR-101 |
| `ingestion/to_bronze/ms_krs/load.py` | BR-101 |
| `ingestion/to_bronze/mz_health_bulletin/__init__.py` | BR-102 |
| `ingestion/to_bronze/nbp/__init__.py` | BR-103 |
| `ingestion/to_bronze/nbp/load.py` | BR-103 |
| `ingestion/to_bronze/nbp_banking/__init__.py` | BR-104 |
| `ingestion/to_bronze/nbp_banking/load.py` | BR-104 |
| `ingestion/to_bronze/nbp_bop/__init__.py` | BR-105 |
| `ingestion/to_bronze/nbp_bop/load.py` | BR-105 |
| `ingestion/to_bronze/nbp_financial/__init__.py` | BR-106 |
| `ingestion/to_bronze/nbp_financial/load.py` | BR-106 |
| `ingestion/to_bronze/nbp_interest_rates/__init__.py` | BR-107 |
| `ingestion/to_bronze/nbp_interest_rates/load.py` | BR-107 |
| `ingestion/to_bronze/nbp_markets/__init__.py` | BR-108 |
| `ingestion/to_bronze/nbp_markets/load.py` | BR-108 |
| `ingestion/to_bronze/nbp_monetary/__init__.py` | BR-109 |
| `ingestion/to_bronze/nbp_monetary/load.py` | BR-109 |
| `ingestion/to_bronze/nbp_monetary_policy/__init__.py` | BR-110 |
| `ingestion/to_bronze/nbp_monetary_policy/load.py` | BR-110 |
| `ingestion/to_bronze/nbp_payments/__init__.py` | BR-111 |
| `ingestion/to_bronze/nbp_payments/load.py` | BR-111 |
| `ingestion/to_bronze/nbp_prices/__init__.py` | BR-112 |
| `ingestion/to_bronze/nbp_prices/load.py` | BR-112 |
| `ingestion/to_bronze/nbp_reserves/__init__.py` | BR-113 |
| `ingestion/to_bronze/nbp_reserves/load.py` | BR-113 |
| `ingestion/to_bronze/news_feeds/__init__.py` | BR-114 |
| `ingestion/to_bronze/news_feeds/load.py` | BR-114 |
| `ingestion/to_bronze/nfz_contracts/__init__.py` | BR-115 |
| `ingestion/to_bronze/nfz_contracts/load.py` | BR-115 |
| `ingestion/to_bronze/nfz_pharmacy_refunds/__init__.py` | BR-116 |
| `ingestion/to_bronze/nfz_pharmacy_refunds/load.py` | BR-116 |
| `ingestion/to_bronze/nfz_services/__init__.py` | BR-117 |
| `ingestion/to_bronze/nfz_services/load.py` | BR-117 |
| `ingestion/to_bronze/nfz_waiting_times/__init__.py` | BR-118 |
| `ingestion/to_bronze/nfz_waiting_times/load.py` | BR-118 |
| `ingestion/to_bronze/nid_monuments/__init__.py` | BR-119 |
| `ingestion/to_bronze/nid_monuments/load.py` | BR-119 |
| `ingestion/to_bronze/oecd/__init__.py` | BR-120 |
| `ingestion/to_bronze/oecd/load.py` | BR-120 |
| `ingestion/to_bronze/openalex/__init__.py` | BR-121 |
| `ingestion/to_bronze/openalex/load.py` | BR-121 |
| `ingestion/to_bronze/opendata_org/__init__.py` | BR-122 |
| `ingestion/to_bronze/opendata_org/entities.py` | BR-122 |
| `ingestion/to_bronze/osm_poland/__init__.py` | BR-123 |
| `ingestion/to_bronze/osm_poland/load.py` | BR-123 |
| `ingestion/to_bronze/otomoto/__init__.py` | BR-124 |
| `ingestion/to_bronze/otomoto/load.py` | BR-124 |
| `ingestion/to_bronze/owid/__init__.py` | BR-125 |
| `ingestion/to_bronze/owid/load.py` | BR-125 |
| `ingestion/to_bronze/pig_boreholes/__init__.py` | BR-126 |
| `ingestion/to_bronze/pig_boreholes/load.py` | BR-126 |
| `ingestion/to_bronze/pig_midas/__init__.py` | BR-127 |
| `ingestion/to_bronze/pig_midas/load.py` | BR-127 |
| `ingestion/to_bronze/pkw/__init__.py` | BR-128 |
| `ingestion/to_bronze/pkw/load.py` | BR-128 |
| `ingestion/to_bronze/policja_statistics/__init__.py` | BR-129 |
| `ingestion/to_bronze/policja_statistics/load.py` | BR-129 |
| `ingestion/to_bronze/pse_reports/__init__.py` | BR-130 |
| `ingestion/to_bronze/pse_reports/load.py` | BR-130 |
| `ingestion/to_bronze/pzh_epimeld/__init__.py` | BR-131 |
| `ingestion/to_bronze/pzh_epimeld/load.py` | BR-131 |
| `ingestion/to_bronze/radon/__init__.py` | BR-132 |
| `ingestion/to_bronze/radon/load.py` | BR-132 |
| `ingestion/to_bronze/release_calendars/__init__.py` | BR-133 |
| `ingestion/to_bronze/release_calendars/load.py` | BR-133 |
| `ingestion/to_bronze/rpwdl/__init__.py` | BR-134 |
| `ingestion/to_bronze/rpwdl/load.py` | BR-134 |
| `ingestion/to_bronze/rspo/__init__.py` | BR-135 |
| `ingestion/to_bronze/rspo/load.py` | BR-135 |
| `ingestion/to_bronze/sdds_calendar/__init__.py` | BR-136 |
| `ingestion/to_bronze/sejm/__init__.py` | BR-137 |
| `ingestion/to_bronze/sejm/load.py` | BR-137 |
| `ingestion/to_bronze/senat/__init__.py` | BR-138 |
| `ingestion/to_bronze/senat/load.py` | BR-138 |
| `ingestion/to_bronze/sw_statistics/__init__.py` | BR-139 |
| `ingestion/to_bronze/ted_notices/__init__.py` | BR-140 |
| `ingestion/to_bronze/ted_notices/load.py` | BR-140 |
| `ingestion/to_bronze/ulc_airports/__init__.py` | BR-141 |
| `ingestion/to_bronze/ulc_airports/load.py` | BR-141 |
| `ingestion/to_bronze/un_sdg/__init__.py` | BR-142 |
| `ingestion/to_bronze/un_sdg/load.py` | BR-142 |
| `ingestion/to_bronze/un_wpp/__init__.py` | BR-143 |
| `ingestion/to_bronze/un_wpp/load.py` | BR-143 |
| `ingestion/to_bronze/unctad/__init__.py` | BR-144 |
| `ingestion/to_bronze/unctad/load.py` | BR-144 |
| `ingestion/to_bronze/undata/__init__.py` | BR-145 |
| `ingestion/to_bronze/undata/load.py` | BR-145 |
| `ingestion/to_bronze/undp_hdr/__init__.py` | BR-146 |
| `ingestion/to_bronze/undp_hdr/load.py` | BR-146 |
| `ingestion/to_bronze/unece/__init__.py` | BR-147 |
| `ingestion/to_bronze/unece/load.py` | BR-147 |
| `ingestion/to_bronze/unesco_uis/__init__.py` | BR-148 |
| `ingestion/to_bronze/unesco_uis/load.py` | BR-148 |
| `ingestion/to_bronze/unhcr/__init__.py` | BR-149 |
| `ingestion/to_bronze/unhcr/load.py` | BR-149 |
| `ingestion/to_bronze/uokik_decisions/__init__.py` | BR-150 |
| `ingestion/to_bronze/uokik_decisions/load.py` | BR-150 |
| `ingestion/to_bronze/uprp_statistics/__init__.py` | BR-151 |
| `ingestion/to_bronze/ure_prices/__init__.py` | BR-152 |
| `ingestion/to_bronze/ure_prices/load.py` | BR-152 |
| `ingestion/to_bronze/uzp_bzp/__init__.py` | BR-153 |
| `ingestion/to_bronze/uzp_bzp/load.py` | BR-153 |
| `ingestion/to_bronze/who/__init__.py` | BR-154 |
| `ingestion/to_bronze/who/load.py` | BR-154 |
| `ingestion/to_bronze/wikidata/__init__.py` | BR-155 |
| `ingestion/to_bronze/wikidata/load.py` | BR-155 |
| `ingestion/to_bronze/wikimedia_pageviews/__init__.py` | BR-156 |
| `ingestion/to_bronze/wikimedia_pageviews/load.py` | BR-156 |
| `ingestion/to_bronze/wipo_ip_stats/__init__.py` | BR-157 |
| `ingestion/to_bronze/wipo_ip_stats/load.py` | BR-157 |
| `ingestion/to_bronze/wody_polskie_apgw/__init__.py` | BR-158 |
| `ingestion/to_bronze/wody_polskie_apgw/load.py` | BR-158 |
| `ingestion/to_bronze/world_bank_edstats/__init__.py` | BR-159 |
| `ingestion/to_bronze/world_bank_edstats/load.py` | BR-159 |
| `ingestion/to_bronze/world_bank_es/__init__.py` | BR-160 |
| `ingestion/to_bronze/world_bank_es/load.py` | BR-160 |
| `ingestion/to_bronze/world_bank_findex/__init__.py` | BR-161 |
| `ingestion/to_bronze/world_bank_findex/load.py` | BR-161 |
| `ingestion/to_bronze/world_bank_gem/__init__.py` | BR-162 |
| `ingestion/to_bronze/world_bank_gem/load.py` | BR-162 |
| `ingestion/to_bronze/world_bank_icp/__init__.py` | BR-163 |
| `ingestion/to_bronze/world_bank_icp/load.py` | BR-163 |
| `ingestion/to_bronze/world_bank_ids/__init__.py` | BR-164 |
| `ingestion/to_bronze/world_bank_ids/load.py` | BR-164 |
| `ingestion/to_bronze/world_bank_wdi/__init__.py` | BR-165 |
| `ingestion/to_bronze/world_bank_wdi/load.py` | BR-165 |
| `ingestion/to_bronze/world_bank_wgi/__init__.py` | BR-166 |
| `ingestion/to_bronze/world_bank_wgi/load.py` | BR-166 |
| `ingestion/to_bronze/wto_stats/__init__.py` | BR-167 |
| `ingestion/to_bronze/wto_stats/load.py` | BR-167 |
| `ingestion/to_bronze/xbrl_filings/__init__.py` | BR-168 |
| `ingestion/to_bronze/xbrl_filings/load.py` | BR-168 |
| `ingestion/to_bronze/zus_psz/__init__.py` | BR-169 |
| `ingestion/to_bronze/zus_psz/load.py` | BR-169 |
| `ingestion/to_bronze/zus_yearbook/__init__.py` | BR-170 |
| `ingestion/to_bronze/zus_yearbook/load.py` | BR-170 |
| `run.py` | BR-10, BR-21, BR-01 |
