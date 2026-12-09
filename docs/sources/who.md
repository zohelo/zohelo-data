# WHO data.who.int (indicator files) (`who`)

**Built (12 Nov 2026, register GL-025).** Every data.who.int indicator page links its complete data as one CSV,
`https://srhdpeuwpubsa.blob.core.windows.net/whdh/DATADOT/INDICATOR/<uid>_ALL_LATEST.csv`. `who.yaml` lands two
through the shared `bulk_file` pattern, version = the file's Last-Modified: `life_expectancy` (90E2E48,
WHOSIS_000001) and `hale` (C64284D, WHOSIS_000002), every country, WHO region, income group and World, 2000–2021,
by sex: 25,872 rows (Dev trial 43159213097). This is the CC BY 4.0 route to the GHO indicators; the GHO OData
API (GL-024) stays parked for its terms. Bronze: `bronze.who_observations` (CSV columns lower-cased, values as
text). Silver: `silver.who_observations` (grain entity × geo_type × geo_code_m49 × year × sex, value with
bounds). Gold: `gold_stage.build_who` — both indicators for the EU27 members (M49, macro `poc_m49_eu27`) and World, sex
as breakdown (KPI life_expectancy). Refresh full (D32). Terms: CC BY 4.0 with WHO's additional terms, licence
row `cc_by_4_0_who`. Restart unit: one indicator file.

## Gold by rule

The source's rules for the per-block Gold load (`gold.observations`, D35; the shared design is
[gold-coverage.md](../gold-coverage.md)).

**Measure key.** `who:who_observations:years:<indicator code>@A`: life expectancy (WHOSIS_000001) and healthy life
expectancy (WHOSIS_000002) at birth, the sexes their breakdown (`{"sex": "T|F|M"}`); the point estimate only, the
bounds stay in Silver, as the curated stage. Areas `<type>:<M49 code>`: COUNTRY and the two territory types by their
M49 code through ISO 3166-1 numeric → alpha-3 (`gold_who_map.sql`, the list `gold_iso3166_numeric.sql` that UNdata's
map reads too); WHO regions and World Bank income groups stay `_X` with their code, GLOBAL:1 is the World.

**Cells that are not plain observed values.** A row without a value, a row not in state `PUBLISHED`, a period that
is not a year and a year after the year of the file's version (a projection; none today) are not loaded; no flags
(`ok`).
