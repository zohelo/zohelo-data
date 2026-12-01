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
one column (position 7, the first-time column of the A15-A19 group, reads "C00-C97, D00-D48 … po raz pierwszy" in every
year); the curated build stage leaves the condition tables out, the per-block load names their columns by place
("Gold by rule").

Gold: block model `poc_build_cez_care_reports` (`macros/sources/cez_care_reports.sql`), frequency A, unit `number` as
published ("Liczba …"), one measure per table column, `cez_care_reports:<mz06|mz11>:number:<table>_c<column>`,
measure name = the table's English name and the newest year's heading as published. MZ-06 school years have date_key
1 January of the year they start (period_label `2023/2024`); MZ-11 report years 1 January. Areas: `PL`, powiats by
their 4-digit TERYT code, voivodeships by name. Not in the build stage: the two ICD-10 condition tables (about 114,000
values a year); they are in the per-block Gold load with every other value ("Gold by rule"). Draft KPIs `phc_declared_persons` (phc_declarations_c02) and
`pupils_school_nurse_active_care` (school_nurses_all_c09); no metrics models yet.

Dev trial 46625028081 (probe 46620761972): 65 files, 3.25 MB, in 444 s, the second Landing run downloaded nothing;
Bronze 722,315 cells, 0 rejected, the second load appended nothing; Silver 700,355 rows (140,071 per report year,
2019 to 2023; 380 powiats in every powiat table; 70,831 published zeros, kept), 22 tests and the two data tests, 0
failures; Gold 136,475 rows, 171 measures, 0 duplicates by series_key × date_key, every area matched.

Limits stated by the publisher: providers with an NFZ contract only, not those of the Ministries of the Interior and
of Justice. Attribution: "Źródło: Centrum e-Zdrowia, dane.gov.pl".

**Full coverage (#3523, owner decision O36):** every published value of `silver.cez_care_values`, all thirteen tables
and report years, the two ICD-10 condition tables included, goes to the per-block Gold tables
(`gold.cez_care_reports_observations`, `_series`, `_measures`, `_geography`; activity `gold.observations`, D35; rule
under "Gold by rule" below). The curated `build_cez_care_reports`, its KPIs and the published layer are unchanged. Dev
trial 46641265613 (1 Dec 2026; production had Bronze from Pipeline run 46635248473 but no Silver yet, so main's Silver
model was built from it into scratch, its yml tests and `cez_care_values_complete` passing): 700,355 rows, every
Silver value (condition tables 563,880), 140,071 series, 261 measures (condition tables 90: 26 children's and 19
adults' groups × 2), 0 duplicates by series_key × date_key, 0 rejected, all 397 area codes matched; every one of the
136,475 rows of the curated stage found under its rule key with the same value. Poland, I10-I15 (hypertensive
diseases), persons aged 19+ with the condition: 4,646,119 in 2023 (501,778 found for the first time); J45 (asthma),
children and youth: 245,236 (39,108). In 85,720 of the 85,725 group × area × year totals the printed total equals the
sum of the age columns; 5 differ by at most 5 and are kept as published. No first-time count exceeds its group's
total.

## Gold by rule

The source's rules for the per-block Gold load (`gold.observations`, D35; the shared design is
[gold-coverage.md](../gold-coverage.md)). The Silver table is one block (`cez_care_values`); its stage is
`warehouse/entity/gold_cez_care_reports_build.sql`.

**Measure key.** `cez_care_reports:cez_care_values:number:<measure codes>@A`, unit `number` as published ("Liczba …";
`unit_map` → `number`), frequency A: 1 January of the report year (MZ-11, period label `2023`) or of the year the
school year starts (MZ-06, period label `2023/2024`).

- The eleven plain tables: `<table>.c<column, two digits>`, one measure per column, no breakdown, as the curated
  stage (`<table>_c<nn>` there). Name: the table and the column heading of the newest report year as published.
- The two condition tables: each is a row of ICD-10 groups, every group a run of columns in a fixed order: children 7
  (total, ages 0-2, 3-4, 5-9, 10-14, 15-18, persons in whom the condition was found for the first time in the year),
  adults 6 (total, 19-34, 35-54, 55-64, 65 and more, first time). Group `g<gg>` (from 01) holds positions
  2 + (g − 1) × run to 1 + g × run. Measures `<table>.g<gg>.persons` (persons with the condition on 31 December,
  breakdown `{"age": …}`, `_T` = the printed total, label "ogółem"; `is_total` on `_T` only) and
  `<table>.g<gg>.first_time` (no breakdown). Name: the table, the ICD-10 code as printed in the group's total column of
  the newest year, the column range and the kind.

**Why by place, and the guard.** The position is the key because the Silver test `cez_care_values_complete` keeps one
heading per table and position in every year (a moved column fails Silver). The Dev trial checked every heading of
both tables against its place in the run (total, each age band, first time): all 296 positions match. Names are taken
only from the total column of each group, because the publisher's other headings carry defects: adults' position 7
reads "C00-C97, D00-D48 osoby u których … po raz pierwszy" but is the A15-A19, B90 group's first-time column (the
group's total, position 2, is the sum of positions 3-6; the C00-C97 group's own first-time column is position 13);
children's position 46 reads "EF50" and 75 "H52w"; the first-time column of "Inne wady rozwojowe" (155) is worded
"osoby u których stwierdzono inne wady rozwojowe". The children's table prints **G80 for two groups** (columns 23-29
and 65-71) with different values; both are loaded as printed, the column range in the name tells them apart, and the
group number, not the code, is in the key. Which ICD-10 group columns 23-29 really hold is not stated by the
publisher (by their place between E00-E07 and E40-E46 they may be E10-E14); this is not guessed.

**Geography.** `PL`, the powiat by its 4-digit TERYT code, the voivodeship by its name in capitals, through the source's
static rows of the map (`macros/sources/cez_care_reports.sql`); a code without a Gold area would stay `_X` with its code.

**Cells that are not plain observed values.** None are dropped: Silver holds only numbers (`value_status` `ok`, its
test); an empty field is no cell in Bronze and no row in Silver, never 0. A published 0 stays 0 (70,831). Printed
totals are kept as published even where they differ from the sum of the age columns; nothing is summed or derived.
