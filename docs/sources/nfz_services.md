# NFZ statistics API, services (`nfz_services`)

**Built (register PLS-012, #2929).** NFZ publishes no bulk file of its hospital statistics (JGP); the API
`https://api.nfz.gov.pl/app-stat-api-jgp/` (version 1.1, Swagger at `/swagger/v1.1/swagger.json`) answers one
table per request, at most 25 rows a page. robots.txt answers 404; the terms allow 10 requests per second per IP,
the extractor makes one request at a time with a 0.7 s pause, bounded retries with backoff on 429, 5xx (also the
API's `"error-result": "Maintenance"` 500) and timeouts, and stops a run after three benefits in a row failed.

**Entity:** one benefit = catalog + dictionary entry (NFZ product code). Catalogs 1a homogeneous patient groups
(JGP, 883 on 12 Nov 2026), 1b separate benefits (134), 1c benefits added up (273), 1d radiotherapy (43),
1w highly specialised benefits (14). `ingestion/to_landing/nfz_services/` lands per benefit one ZIP of the exact
answers: the `index-of-tables` answer (asked by the dictionary *name*: the code answers `data: null`) and, for every
basic-data table it lists (type `general-data`, one per year 2009-2024, plus part-year tables where a benefit changed
within a year), every page for Poland (`branch=false`) and by NFZ regional branch (`branch=true`); and per catalog
one ZIP of the dictionary pages (`benefits_<catalog>`). Two 1b entries share a name (5.52.01.0001492 and
5.52.01.0001497, "POBRANIE NERKI OD DAWCY ŻYWEGO"): the index, asked by name, serves one product, so the other is
landed as its index only and recorded in `bronze.nfz_services_rejected_files` with that reason.

**Not loaded** (this is not full coverage of the API): the hospital-type splits (`hospitalType=true`) and the other
table types: sex, age, admission type (also NFZ-categorised), discharge type, healthcare services, product
categories, length-of-stay histograms, ICD-9 procedures, ICD-10 diagnoses. Age and sex nationally would add two
requests per benefit and year (8 and 4 rows), doubling the national requests.

**Version:** the API gives no update date (`meta.date-modified` is the time of the request, so the bytes of an
unchanged answer differ every time). A copy is written only when the digest of its answers' `data` members (in the
receipt with every member's URL, SHA-256 and digest) differs from the newest copy; version = download time. Each
weekly run asks the dictionaries (56 pages), six canary benefits (the KPI groups and one 1d and one 1w benefit) and
a quarter of the other benefits' indexes; an unchanged index costs that one request. A changed canary index means a
new year: every benefit is asked in that run. A fifty-second of the benefits is read whole each week, so a revision
under unchanged table ids is landed within a year. Restart unit: one benefit (complete or not there).

**Initial load:** 1,347 index requests + 2 × ~13,200 benefit-years + 56 dictionary pages ≈ 27,800 requests at the
1.50 s per request measured in Dev trial 43328619774 ≈ 11.6 hours, so three weekly runs of the 330-minute budget;
missing benefits first, the canaries first among them. A run that ends on the budget reports
`not_started_time_budget` and exits 2 (as ICP and GEM); the next run continues. A transient R2 throttle (a bare
HTTP 429 on HeadObject) is retried.

**Bronze:** `bronze.nfz_services_benefits` (one row per dictionary entry) and `bronze.nfz_services_basic_data` (one
row per record of a basic-data answer, values as the exact JSON number text; one `empty_table` row per listed table
without records and one `no_table` row per benefit without basic-data tables). **Silver:**
`silver.nfz_services_benefits` (catalog × code) and `silver.nfz_services_basic_data` (catalog × code × period ×
area: `PL` or the NFZ branch code 01-16), every value a double so decimal text is never rounded (a median stay of
2.5 days stays 2.5): counts, per cent (0-100), hospitalisations per patient (`ratio-of-rehospitalizations`, e.g.
1.21), days, PLN and NFZ points. Small counts are published as they are (1, 2); a branch the API lists without
hospitalisations keeps its row of zeros (1,703 rows in Dev trial 43328619774): there the API's 0 for the ratio and the length
of stay is a placeholder, so Silver sets those (and the average values) to null and keeps the counts and shares
(`without_hospitalisations`). A value the API does not publish is null (average values after 2016,
`percentage-of-sections` of several benefits) and never becomes 0. A table whose answer gives one area twice is kept
whole in Silver (`area_records` > 1), left out of Gold and listed by the warning test
`tests/nfz_services_repeated_areas.sql`; nothing is chosen between.

**Gold:** `gold_stage.build_nfz_services`, block = catalog, frequency A (part-year tables stay in Silver). Each benefit is
its own measure, `nfz_services:<catalog>:<unit>:<product code>:<measure>` (no total over benefits exists). Built:
hospitalisations and patients of every benefit for Poland, and every published measure for Poland and the 16
branches (branch code n → voivodeship TERC 2n, `poc_geography__nfz_services()`) of the JGP groups N01 childbirth,
H13 primary total hip replacement, H15 primary total knee replacement and A48 stroke unit > 7 days. The other
series are not in this stage (they are in the per-block tables, below): every published value of every benefit by branch would be about 1.5 million rows (≈ 196,500
Silver rows × 7.7 published values), above the 1 M limit of a build stage and more than `gold.fact_annual` holds in
all (1,500,334 rows on 12 Nov 2026, ceiling then 1,500,000, D28 exception #2294). The built scope is about 33,000 rows. KPIs
(draft): `childbirth_hospitalisations`, `hip_replacements`, `knee_replacements`, `stroke_unit_hospitalisations`.

**Gold, full coverage (#3486).** Every published basic-data value of every benefit, for Poland and the 16 branches,
from the whole-year tables of `silver.nfz_services_basic_data`, by rule in `gold.nfz_services_*` (`gold.observations`,
D35; rule under "Gold by rule" below). The curated `build_nfz_services` stays the KPI layer and is unchanged; each of
its rows is also a row of the new table (same area, year and value). Dev trial 46582696005 (production Silver, 1 Dec
2026): 1,588,034 rows (every non-null field of the 195,659 whole-year, single-record Silver rows), 199,103 series,
12,498 measures of 1,342 benefits, 2009-2024, Poland and all 16 branches matched; 0 duplicates by series_key ×
date_key; all 30,900 curated rows found. Since 8 Dec 2026 the part-year tables that are exact half-years are loaded
too, as their own measures with frequency S (D35; Dev trial 47990509988, production Silver: 6,605 values of 799 Silver
rows, 2013, 2018 and 2020, 2,478 first and 4,127 second halves, 401 measures; the whole-year rows unchanged at
1,588,034; 1,594,639 rows, 205,708 series, 12,899 measures, 0 duplicates by series_key × date_key; no half-year sits
beside a whole-year table of its benefit). Left out: the other part-year tables (374 Silver rows, 3,860 values, 16
benefit-years, 2013-2018, e.g. 1 February-31 December 2014, January 2014, 1 January-30 April 2014: periods that
start or end with a change of the benefit; the fourth quarters of 2013 and 2018, 85 rows, could be loaded as their
own `@Q` measures later) and the repeated areas (56 records, 336 values, 28 tables of 2023).

**Terms:** Regulamin API Statystyki NFZ – Świadczenia v1.1 (https://api.nfz.gov.pl/app-stat-api-jgp/terms, read in
the probe of 12 Nov 2026): the source must be stated by giving https://api.nfz.gov.pl/; the user may not modify the
data; no overloading; no licence is named and commercial reuse is not addressed. Licence row
`nfz_api_terms_services` (open-conditional): values are kept and shown as published, never rescaled or rounded.

## Gold by rule

The source's rules for the per-block Gold load (`gold.observations`, D35; the shared design is
[gold-coverage.md](../gold-coverage.md)). The block is `nfz_services_basic_data` (the Silver table; stage
`warehouse/entity/gold_nfz_services_build.sql`).

**Measure key.** `nfz_services:nfz_services_basic_data:<unit>:<catalog>:<benefit code>:<field>@<A|S>`: each benefit is its
own measure, as in the curated stage (the API publishes no total over benefits, and the catalogs overlap), the catalog
stays in the key because a product code is only unique within it, and the eleven basic-data fields (`hospitalisations`,
`patients`, `hospitalisations_per_patient`, `percentage`, `percentage_of_section`, `stay_median`, `stay_mode`,
`value_per_stay`, `value_per_stay_points`, `value_per_group`, `value_per_group_points`) each have their unit as
published (`hospitalisations`, `persons`, `hospitalisations_per_patient`, `pct`, `days`, `PLN`, `points`; the
source's `unit_map` rows). The year is the period (1 January, frequency A); a part-year table that is exactly 1
January-30 June or 1 July-31 December is a half-year (1 January or 1 July, frequency S, label `<year>-S1`/`-S2`) and
its own measure (`@S`), never folded into the year; breakdown `{}`. The name is the benefit's name in its newest whole
year (a benefit with half-years only: its newest half-year), its catalog and code, and the field. Areas by the source's static rows of the map (`PL`;
branch code n → `TERC:2n`).

**Cells that are not plain observed values.** A null is no row: a value the API does not publish (average values after
2016, `percentage-of-sections` of several benefits) and the ratio, lengths of stay and average values of a row without
hospitalisations (the API's placeholder 0, null in Silver). The counts and shares of such a row are published zeros and
are loaded. Any other part-year table (a benefit changed within a year, with its own dates, e.g. 1 February-31
December) fits no frequency and is not loaded; a half-year that two tables of one benefit cover for one area is not
loaded either (nothing is chosen between; none on 8 Dec 2026). A table whose answer repeats an area keeps every record in Silver (`area_records` > 1); none of them is loaded
and nothing is chosen between. Values are never rescaled or rounded (the API terms forbid modifying the data).
