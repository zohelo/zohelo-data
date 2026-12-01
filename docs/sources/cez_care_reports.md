# Centrum e-Zdrowia MZ-06 and MZ-11 statements (`cez_care_reports`)

**Built (Dec 2026, register PLS-040; #3516).** Route: Centrum e-Zdrowia (dane.gov.pl institution 51) publishes one
dataset a year, "Zestawienia z realizacji opieki zdrowotnej nad uczniami w szkołach oraz z działalności ambulatoryjnej
opieki zdrowotnej w <year> roku", licence "CC0 1.0" on every record: datasets 2108 (2019), 3399 (2020), 3400 (2021),
4610 (2022) and 20654 (titled 2025; its files say MZ-11 2023 and school year 2023/2024). Each holds thirteen tables
of the Ministry of Health reports MZ-06 (health care of school pupils) and MZ-11 (outpatient care), CSV (2019, 2022,
2025, `;`, UTF-8 with BOM, one file Windows-1250) or XLSX (2020, 2021, one sheet).

`ingestion/to_landing/cez_care_reports/` lists institution 51's datasets and each matching dataset's resources from
the portal's public API (`/1.4/institutions/51/datasets`, `/1.4/datasets/<id>/resources`, sort=id, the listed count
checked), one request at a time, and lands every table file whose URL is not landed yet through the shared bulk_file
pattern, 3 s apart. A resource is assigned to a table by its title (13 patterns); a resource that matches none, two
resources of one table in a dataset, or a file that is neither CSV nor XLSX stops the run (no choice by position).
Entity = `<table>_d<dataset>`; version = Last-Modified; restart unit: one file. A new report year arrives as a new
dataset (29 Nov 2024, 15 Dec 2025); the schedule checks monthly (about six API requests, no download when nothing is
new).

| Table (`table_code`) | Report | Areas | Columns |
|---|---|---|---|
| `school_nurses_primary`, `school_nurses_all` | MZ-06 | Poland, 16 voivodeships | 19 |
| `outpatient_forms` | MZ-11 | Poland, 16 voivodeships | 66 (by ward code) |
| `active_care_children`, `active_care_adults` | MZ-11 | Poland, powiats | 7, 6 |
| `conditions_children`, `conditions_adults` | MZ-11 | Poland, powiats | 182, 114 (ICD-10 group × age band) |
| `infant_checkups`, `infant_advice`, `preventive_exams` | MZ-11 | Poland, powiats | 20, 3, 21 |
| `nurse_infant_visits`, `midwife_infant_visits`, `phc_declarations` | MZ-11 | Poland, powiats | 5, 3, 2 |

Bronze `bronze.cez_care_reports_cells`: the files are report tables (title, notes, source line, heading row, area
rows, sometimes notes after them) whose layouts differ between tables and years, so Bronze keeps every non-empty cell
as published text with row and column (the columns of `ingestion/common/xlsx_cells.py`, the same for CSV and XLSX).
Rejected (`bronze.cez_care_reports_rejected_files`): an undeclared table, a workbook with more than one sheet, a CSV
that is not `;`-delimited, a file without cells.

Silver `silver.cez_care_values`, grain entity × area_code × column_number: the heading row is the row whose first cell
reads "Kod powiatu", "Powiat" or "Województwo" (one per file); area rows below it are POLSKA (`PL`), a TERYT powiat code
(padded to four digits; the 2019 and 2022 CSVs drop the leading zero) or a voivodeship name (in capitals); any other
row below the headings may hold only its first cell, otherwise the value is `unexpected_row` and fails a test.
Report year = the year of the dataset's MZ-11 source lines (all equal), else the first year of its MZ-06 school year
(dataset 2108). The title is not used, and neither is a file's own MZ-06 line when it disagrees: dataset 4610's
primary-school file says 2021/2022 although its values differ from that year's file in dataset 3400. Column headings
are kept as published; the publisher re-spelt some between years ('ucznów'/'uczniów', 'oporad'/'porad',
'objetych'/'objętych', numbered repeats 'w tym na terenie szkoły2'), so `heading_key` unifies them and the test
`cez_care_values_complete` requires one heading_key per table and column position in every year: the position is the
key, with that guard. Known publisher defect kept as published: in `conditions_adults` some headings are shifted by
one column (position 6 reads "C00-C97, D00-D48 … po raz pierwszy" after the five A15-A19 columns); this table is not in
the build stage.

Gold: block model `poc_build_cez_care_reports` (`macros/sources/cez_care_reports.sql`), frequency A, unit `number` as
published ("Liczba …"), one measure per table column, `cez_care_reports:<mz06|mz11>:number:<table>_c<column>`,
measure name = the table's English name and the newest year's heading as published. MZ-06 school years have date_key
1 January of the year they start (period_label `2023/2024`); MZ-11 report years 1 January. Areas: `PL`, powiats by
their 4-digit TERYT code, voivodeships by name. Not in the build stage: the two ICD-10 condition tables (about 114,000
values a year), left for the per-block Gold load (D35). Draft KPIs `phc_declared_persons` (phc_declarations_c02) and
`pupils_school_nurse_active_care` (school_nurses_all_c09); no metrics models yet.

Dev trial 46625028081 (probe 46620761972): 65 files, 3.25 MB, in 444 s, the second Landing run downloaded nothing;
Bronze 722,315 cells, 0 rejected, the second load appended nothing; Silver 700,355 rows (140,071 per report year,
2019 to 2023; 380 powiats in every powiat table; 70,831 published zeros, kept), 22 tests and the two data tests, 0
failures; Gold 136,475 rows, 171 measures, 0 duplicates by series_key × date_key, every area matched.

Limits stated by the publisher: providers with an NFZ contract only, not those of the Ministries of the Interior and
of Justice. Attribution: "Źródło: Centrum e-Zdrowia, dane.gov.pl".
