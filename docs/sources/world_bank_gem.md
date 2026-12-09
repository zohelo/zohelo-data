# World Bank Global Economic Monitor (`world_bank_gem`)

**Built (12 Nov 2026, register GL-006); every series for every economy since #2904.** DataBank's bulk file
GemDataEXTR.zip is stale (last modified 2024-03-05; the source was updated 2026-09-08), so GEM comes from the World
Bank API v2, source 15, like ICP (decision of 12 Nov 2026). The API does not finish a request for every economy or
for several series (HTTP 524 after 300 s); one series for 27 economies answered in about 70 s on 12 Nov, one series
for 50 economies in 1.6 s on 30 Nov (Dev probe 46403920802). `ingestion/to_landing/world_bank_gem/` (the ICP
extractor's fetch, JSON check and write) therefore lands one file per series × country group: all 36 series of
source 15 (`SERIES`), the 220 economies of the catalogue (countries and the World Bank's groups) in ten fixed groups
by the first letter of the ISO alpha-3 code (`A-B` … `W-Z`, at most 33 each), entity
`series_<id>__countries_<A-B>`, version = the source's `lastupdated`, so a weekly run makes three catalogue requests
and downloads only after an update. The load is time-budgeted and resumable per entity (exit 2 when the budget ends
first). A group with no value for a series is not landed (`no_values`). A series the catalogue lists but `SERIES`
does not declare ends the run red until it is declared with its unit in Gold.

Bronze: `bronze.gem_observations` (one row per record with a value, number text as published). Silver:
`silver.gem_observations` (grain series × country × period code; frequency A/Q/M from the code). Bronze still holds
the first build's entities `series_<id>` (eight series, EU27 members): Silver reads a series × economy from its
group's file whenever that file holds it and from the first build's file only until then, never mixed.

Gold: `gold_stage.build_world_bank_gem` (the KPI stage) keeps its eight series (CPI % y-o-y and index, core CPI, industrial
production, unemployment rate, retail sales volume, LCU per US$, real GDP), each at one frequency (monthly; real
GDP quarterly), EU27 members; KPIs `cpi_annual_rate` and `unemployment_rate_monthly_sa` (draft). Every series,
economy and frequency is in Gold by rule (`gold.world_bank_gem_observations`, `warehouse/entity/gold_world_bank_gem_build.sql`):
the unit as the series name states it (D33, nothing rescaled; `index` where the name gives no base, `as named` for
TOTRESV and TOT), WLT = World (`WB:WLD`), the World Bank's other groups (AME, DEV, EMD …) `_X` with their code. Retail sales
cover 16 EU members, not Poland. Refresh full (D32). Terms: CC BY 4.0 (Data Catalog record 0037798), licence row
`cc_by_4_0_world_bank_gem`. Restart unit: one series × country group.

## Gold by rule

The source's rules for the per-block Gold load (`gold.observations`, D35; the shared design is
[gold-coverage.md](../gold-coverage.md)).

**Measure key.** `world_bank_gem:gem_observations:<unit>:<series code>@<A|Q|M>`: a series code is one measure whole
and each frequency GEM publishes it at is a measure of its own (the curated stage keeps one); every series of source
15 for every economy (#2904); units as the series name states them (the curated stage's codes for its eight, `as
named` for TOTRESV and TOT); WLT is the World (`WB:WLD`), the World Bank's other groups stay `_X` with their code.

**Cells that are not plain observed values.** A period that had not ended on the day of the file's version is not
loaded (the annual rows of the current year are an average or a sum of the months so far); no flags (`ok`).
