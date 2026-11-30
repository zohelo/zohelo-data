# GUS PSR 2020 agricultural census tables (`gus_psr2020`)

**Built (12 Nov 2026, register PLS-006, #2897).** One-off census: three table files at fixed `/download/` URLs on
stat.gov.pl, declared as files of the shared `bulk_file` pattern (no extractor code): part 1 (`charakterystyka_cz1`,
national tables) and part 2 (`charakterystyka_cz2`, tables by voivodeship) of "Charakterystyka gospodarstw rolnych w
2020 r.", and the table annex of "Raport z wyników" (`raport_aneks`, the old binary `.xls`; #2922). Entity = one
workbook, version = download time when the SHA-256 changed, restart unit one file. Bronze `bronze.gus_psr2020_cells`
holds every cell of the three files (`.xlsx` with `ingestion/common/xlsx_cells.py`, `.xls` with xlrd through the
decoder of `mrpips_social_assistance`). Silver `silver.gus_psr2020_tables` holds the curated tables, found by title,
column header and (annex) sheet name (`warehouse/macros/gus_tables.sql`). Quarterly check. Licence: GUS terms.

**Block `agricultural_census_2020`.** Part 2: holdings 2010 and 2020 (TABL. 13), agricultural land (TABL. 18), average
agricultural land per holding (TABL. 20), cattle and pigs (TABL. 24) by voivodeship; KPIs `agricultural_holdings`,
`average_farm_area` (draft). Part 1, TABL. 1: holdings and their agricultural land (ha) of Poland by area group of
agricultural land, 2010 and 2020, as measures `farms_area_group` and `agricultural_land_area_group` with the area group
in `breakdown_json` (`le_1` "do 1 ha włącznie", `gt_1` "powyżej 1 ha razem", then `1_2` … `500_1000`, `ge_1000`; the
total row is `{}`), so the part 2 measures and their KPIs keep their rows.

**Block `agricultural_census_report` (#2922).** The eleven voivodeship tables of the annex, Poland and the 16
voivodeships, 2010 and 2020. Each table prints the areas twice, under a row that holds only the year; the `year_rows`
option of the macro takes the period from that row. Values are kept as printed (D33): counts in thousands
(`thousand_farms`, `thousand_heads`, `thousand_households`), areas in `thousand_ha`, fertilisers in `thousand_tonnes`
and `kg_per_ha`, densities per 100 ha or per 100 holdings. The breakdown printed across the columns goes to
`breakdown_json` (the macro's `group` option), the table's total column is `{}`:

| Table | Measure | Breakdown | Unit |
|---|---|---|---|
| Tabl. 4, holdings by type of activity | `holdings` | `activity`: total, `crop_only`, `livestock_only`, `crop_and_livestock` | thousand holdings |
| Tabl. 7, holdings by area group | `holdings` | `area_group`: `0_1` … `100_plus` (the total is Tabl. 4's) | thousand holdings |
| Tabl. 6, average agricultural land | `average_agricultural_land` | `activity` as Tabl. 4 | ha per holding |
| Tabl. 12, land use | `land_area` | `land_use`: total area, agricultural land, in good condition, sown, fallow, permanent crops, meadows, pastures, other agricultural land, forest, other land | thousand ha |
| Tabl. 17, sown area | `sown_area` | `crop`: total, cereals, basic cereals, potatoes, sugar beet, rapeseed, field vegetables | thousand ha |
| Tabl. 22, livestock | `livestock` | `animal`: cattle, cows, pigs, sows, poultry, laying hens | thousand heads |
| Tabl. 24, livestock per 100 ha of agricultural land | `livestock_per_100_ha` | `animal` | heads |
| Tabl. 26, fertilisers (pure component) | `fertiliser_use` | `fertiliser`: mineral, nitrogen, phosphorus, potassium, lime | thousand tonnes |
| Tabl. 27, fertilisers per 1 ha of agricultural land | `fertiliser_use_per_ha` | `fertiliser` | kg |
| Tabl. 32, machines per 100 holdings | `machines_per_100_holdings` | `machine`: tractors, combine, beet and potato harvesters, forage harvesters, field and orchard sprayers | units |
| Tabl. 34, households with a holding user by source of income | `households_with_holder` | `income_source`: agricultural activity, non-agricultural activity, hired work, pensions, other unearned | thousand households |

The annex rounds to thousands, so its holdings and areas are separate measures beside the exact part 2 values and are
not added to the KPIs (one row per source, area and period).

**Left out, with reasons.** In Bronze, not in Silver: the annex's voivodeship structure tables (Tabl. 5, 8, 13, 18,
23: shares of the counts above, derived) and its 18 national tables (Tabl. 1 to 3, 9 to 11, 14 to 16, 19 to 21, 25, 28
to 31, 33: Poland by area group or type of activity with the "of which individual farms" split, in thousands and in
shares, livestock also in livestock units), part 1 TABL. 2 to 12 (characteristics matrices: hundreds of rows of
measures by area group, activity, economic size or farm type, which the shared macro does not read as one table), the
percentage columns of part 1 TABL. 1, and part 2 tables 14 to 17, 19, 21 to 23 and 25 to 36. Macro note: a voivodeship
row whose first value is a number between 1900 and 2099 reads as a year in tables without `year_rows` (the existing
label-year rule); none of the curated part 2 tables has one (the completeness test counts 17 areas).
