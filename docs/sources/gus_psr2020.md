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
| Tabl. 31, tractors and machines | `machines` | `machine` as Tabl. 32 | thousand pieces |
| Tabl. 32, machines per 100 holdings | `machines_per_100_holdings` | `machine`: tractors, combine, beet and potato harvesters, forage harvesters, field and orchard sprayers | units |
| Tabl. 34, households with a holding user by source of income | `households_with_holder` | `income_source`: agricultural activity, non-agricultural activity, hired work, pensions, other unearned | thousand households |

The annex rounds to thousands, so its holdings and areas are separate measures beside the exact part 2 values and are
not added to the KPIs (one row per source, area and period).

**Part 1 characteristics matrices (#2922), Gold by rule.** TABL. 3 to 9, 11 and 12 of part 1 print about a hundred
characteristics of the holdings (general information, land use and sown area, crops by cultivation scale, livestock by
herd size, tractors and machines, plant protection, fertilisation, household income, labour) for Poland, census 2020,
by a breakdown in the columns: area group of agricultural land (TABL. 3; TABL. 4 holdings over 1 ha; TABL. 6 organic
holdings), type of activity (TABL. 5), main income source of the holder's household (TABL. 7, private farms), destination
of the final production (TABL. 8, private farms), sex and age of the manager (TABL. 9), economic size class (TABL. 11),
farm type (TABL. 12). TABL. 3, 4, 5, 11 and 12 are printed twice, the second time ('(dok.)' sheet) for private farms
only. Silver `silver.gus_psr2020_matrix` (`warehouse/macros/gus_matrix.sql`) reads every value cell of these sheets:
20,352 rows, 591 item paths. An item is identified by its headings and label as printed, never by row position: a
heading with an English translation and an upper-case start sets the context, a lower-case heading directly above a
value row is the first line of that row's label ('podstawowe nieukończone i bez' + 'wykształcenia szkolnego'), any
other heading ('osoby w wieku:') applies to the value rows printed right below it; the unit is the unit line above
the item ('w liczbach bezwzględnych', 'w hektarach', 'w sztukach', ...), corrected by the heading in three cases
(below). The columns are matched by their header text (`group_code`). The part 1 Gold rows are written by
`gold.observations` (D35), not by the curated stage, because no KPI reads them.

**National tables by explicit row lists (#2922), Gold by rule with the matrices.** Part 1 TABL. 2 (basic data, 2010
and 2020: holdings, of which producing mainly for sale, agricultural land, average size in ha and in thousand euro of
standard output, livestock units, tractors, NPK per ha, AWU, holdings by economic size class and by farm type; units are
inside the labels) and TABL. 10 (labour input in thousand AWU by area group, 2020: private farms by type of labour and
the holdings of legal persons by type of employee), and twelve national tables of the annex, 2010 and 2020, Poland
with the "w tym gospodarstwa indywidualne" columns: Tabl. 1 (holdings by area group), 2 (by type of activity and area
group), 9 (land use), 10 (land use by area group), 14 (sown area), 15 (sown area by area group), 19 (livestock in heads
and in livestock units), 20 (livestock by area group, and per 100 ha), 25 (fertilisers in thousand tonnes and per ha
of agricultural land, all and in good condition), 28 (tractors by engine power and machines), 29 (tractors and machines
by area group), 33 (households by income source and area group). These tables have no English column and headings the
matrix reader needs, so `warehouse/macros/gus_grid.sql` reads them by an explicit list of the rows, each found by its
label as printed within its block ('W tysiącach hektarów', 'W tysiącach sztuk dużych', a TABL. 2 section heading),
never by row position; a label that matched two rows would give one key twice and fail the Silver unique test. They
are rows of `silver.gus_psr2020_matrix` (1,712 rows; tables `tabl_02`, `tabl_10`, `aneks_01` ... `aneks_33`). In
TABL. 2 the two 2010 cells of "Produkujących głównie na sprzedaż" print '-' beside 856,137 holdings in 2020: a zero is
not plausible, so in TABL. 2 '-' is read as a value not given (no value, status `missing`), not a magnitude zero.

**Left out, with reasons.** In Bronze, not in Silver: the share blocks and tables (percentages of the counts read,
derived): the annex's structure tables (Tabl. 3, 5, 8, 11, 13, 16, 18, 21, 23, 30) and the 'W odsetkach' blocks of
annex Tabl. 1, 9, 14, 28, the 'W % ogółem' rows of part 1 TABL. 2, the 'w odsetkach' block of TABL. 10 and the
percentage columns of part 1 TABL. 1; part 2 tables 14 to 17, 19, 21 to 23 and 25 to 36. In Silver, not in Gold: 358
cells of part 1 marked `ambiguous` (an item path printed on two rows of one table, scope and unit, told apart in print
only by a value row above it; decided per printed row, so every cell of both rows is left out, even in a column where
one copy is empty): in the private-farms TABL. 4, the holder's family members working on the holding by sex and age
for each member group (32 items x 11 columns), and in the private-farms TABL. 3 the heading 'Gospodarstwa, w których
wartość bezpośredniej sprzedaży konsumentom wynosi więcej niż 50% ...' printed twice with different values (2 x 3).
Macro note: a voivodeship row whose first value is a number between 1900 and 2099 reads as a year in tables without
`year_rows` (the existing label-year rule); none of the curated part 2 tables has one (the completeness test counts 17
areas).

## Gold by rule

The source's rules for the per-block Gold load (`gold.observations`, D35; the shared design is
[gold-coverage.md](../gold-coverage.md)). The block is `gus_psr2020_matrix` (the Silver table: the part 1 matrices,
part 1 TABL. 2 and 10 and the annex's national tables); the curated `build_gus_psr2020` stays the KPI layer.

**Measure key.** `gus_psr2020:gus_psr2020_matrix:<unit>:<table>:<item path>@A`: the table (`tabl_02` ... `tabl_12`,
`aneks_01` ... `aneks_33`) and Silver's item path (headings and label joined with ' > ', without a heading's closing
':', identified by text, never by row position; for the explicit row lists the block's path and the row's item as
listed) are the measure; the census year (2020; 2010 also in TABL. 2 and the annex) is the period, so A is the only
frequency. The name is the English
path of the item's first printing. Unit as the table prints it: `number`, `ha`, `heads`, `pieces` ('w sztukach' where
the English says 'units': tractors, machines, treatments, bee hives), `thousand_awu`, `thousand_persons`,
`thousand_eur`, with three corrections by the heading: 'Powierzchnia ...' under 'w liczbach bezwzględnych' is `ha`
(the private-farms TABL. 4 drops the 'w hektarach' line above 'Powierzchnia upraw trwałych'), '... w sztukach dużych'
is `lsu`, 'Zużycie NPK na 1 ha ...' in kilograms is `kg_per_ha`. Values as published (D33). The explicit row lists add the
units `thousand_farms`, `thousand_ha`, `thousand_heads`, `thousand_lsu`, `heads_per_100_ha`, `thousand_tonnes`,
`thousand_pieces`, `thousand_households` (the annex rounds to thousands), `ha_per_holding`, `lsu_per_100_ha` and
`pieces_per_100_ha` (TABL. 2). The breakdown is the row's and the column's (`area_group`, `activity`, `income_source`,
`production`, `sex` and `age_group`, `economic_size`, `farm_type`, `labour`, `land_use`, `crop`, `animal`, `machine`,
`holding_group` `legal_persons` in TABL. 10), plus `{"holding_group": "private_farms"}` on the private-farms printing
and in the "w tym gospodarstwa indywidualne" columns; the total of all holdings is `{}` (`is_total`), and the total
column of TABL. 7 (private farms only) is its total series. TABL. 8 and the annex tables by livestock, machine or
income source have no total column. The labels are the column's header path as printed, a row's breakdown is
labelled with the row's label. `sex_code` is `M` or `F` for the sex columns of
TABL. 9 and `T` for its total and age-only columns (series `sex_key` `_T`); the other tables have no sex breakdown
(`_Z`). Geography Poland (`PL`).

**Breakdown dataset.** The block holds 14 breakdown dimensions, more than the eight slots of
`gold.gus_psr2020_breakdown` (its first load was rejected), so the source declares the table as the dataset of its
combination dimension (`breakdown_dataset` in `ingestion/sources/gus_psr2020.yaml`; docs/model.md "Source-specific
dimensions on subject facts", rule 1): `dataset_key` = `gus_psr2020:gus_psr2020_matrix:<table>`, slots numbered per
table, and a breakdown printed in two tables has one `breakdown_sk` per table. `block_id`, `measure_key` and
`series_key` are unchanged by it.

**Cells that are not plain observed values.** A cell with a GUS symbol and no number ('.' no data, '#' confidential,
'x' not applicable: 2 confidential cells today) is not loaded, nor an empty cell (no Silver row), nor a row Silver marks
`ambiguous`; nothing is 0-filled. '-' (magnitude zero) loads as 0 with status `ok`, except in TABL. 2, where it marks a
value not collected in 2010 (2 cells, not loaded); a stored 0 (more than zero, less than half a unit) loads as 0 with
status `flagged`.
