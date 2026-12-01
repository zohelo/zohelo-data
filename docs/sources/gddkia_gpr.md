# GDDKiA traffic census GPR (`gddkia_gpr`)

**Built (Nov 2026, register PL-ENV-022, #2999).** GDDKiA's Generalny Pomiar Ruchu (road traffic census, every five
years) has one gov.pl page per edition: https://www.gov.pl/web/gddkia/generalny-pomiar-ruchu-2025 (XLSX) and
https://www.gov.pl/web/gddkia/generalny-pomiar-ruchu-20202021 (XLS), attachments at `https://www.gov.pl/attachment/<uuid>`
(a replaced file gets a new uuid). Landed (`ingestion/to_landing/gddkia_gpr/`): table 2, average annual daily traffic
(SDRR) per measured section and vehicle class, of national roads (dk) and voivodeship roads (dw) of both editions, and
the 2020/21 dk erratum (21 sections). A file is identified by the file name the server sends (the 2020/21 links are
labelled only "XLS"); each declared name pattern must match exactly one link, else Landing fails. Entity = one file
(`gpr<edition>_<dk|dw>_sdrr[_errata]`), version = Last-Modified, a copy lands only when the SHA-256 changed; restart
unit one file. Bronze `bronze.gddkia_gpr_cells`: one row per workbook cell (XLSX through `xlsx_cells`, XLS through
xlrd). Silver `silver.gddkia_gpr_sdrr`: edition × road class × section × vehicle class, columns found by header text,
`-` = not measured (no value), the erratum replaces its sections. Gold block `sdrr`
(`warehouse/macros/sources/gddkia_gpr.sql`): length-weighted SDRR of motor vehicles and of trucks and the measured
length, per road class, Poland and voivodeships (the files' "Nr woj." = TERYT code), date = 1 January of the edition
year (2020 for 2020/21); KPI `average_daily_traffic_national_roads` (draft). Checked twice a year. Licence
`unresolved` (gov.pl states no terms for the attachments; owner question in the register), so nothing reaches a
published file. Not loaded: table 1 (section list, coordinates), SDRDR, SDRL, traffic character, SHP, maps,
syntheses, editions before 2020/21 (archive site, not reachable from runners).

**Full coverage (#3515, owner decision O36):** every published value of `silver.gddkia_gpr_sdrr`, the SDRR of each
measured section and vehicle class and each section's length, both road classes and both editions, goes to the
per-block Gold tables (`gold.gddkia_gpr_observations`, `_series`, `_measures`, `_geography`; activity
`gold.observations`, D35; rule under "Gold by rule" below). The curated `build_gddkia_gpr`, its KPI and the published
layer are unchanged. Dev trial 46627165149 (1 Dec 2026; production had Bronze from Pipeline run 46623640415 but no
Silver yet, so main's Silver model was built from it into scratch, its yml tests passing): 104,497 rows, every one of
the 93,364 measured SDRR cells of the 94,793 Silver rows (1,429 `-` cells left out) and the 11,133 section lengths;
68,301 series, 22 measures, editions 2020/21 (47,657 rows) and 2025 (56,840); 0 duplicates by series_key x date_key,
0 rejected; all 16 voivodeship codes matched; 1,322 published zeros kept as 0. The curated network means recomputed
from the new rows equal all 68 motor-vehicle values of `build_gddkia_gpr` (national roads, Poland: 13,568 vehicles
per day in 2020/21, 14,872 in 2025). Busiest national-road section of 2025: S8 in Warsaw, section 10944 (Prymasa
Tysiąclecia – Powązkowska), 195,600 vehicles per day. Across the editions, 1,928 national-road and 2,732
voivodeship-road sections carry the same road and section number in both; 200 section numbers belong to another road
in 2025 and start a new series.

## Gold by rule

The source's rules for the per-block Gold load (`gold.observations`, D35; the shared design is
[gold-coverage.md](../gold-coverage.md)). The Silver table is one block (`gddkia_gpr_sdrr`); its stage is
`warehouse/entity/gold_gddkia_gpr_build.sql`.

**Measure key.** `gddkia_gpr:gddkia_gpr_sdrr:veh_per_day:<road class>.<vehicle class>@A` for the SDRR (vehicles per
day, as published; `unit_map` → `veh_per_day`) and `gddkia_gpr:gddkia_gpr_sdrr:km:<road class>.length_km@A` for the
section's length (km). Road class `dk` (national roads) or `dw` (voivodeship roads); vehicle class `motor_vehicles`
(the SDRR column, all motor vehicles), `motorcycles`, `cars_minibuses` (2020/21 counts passenger cars and minibuses
together), `cars` and `minibuses` (2025 apart), `light_goods_vehicles`, `trucks_without_trailer`,
`trucks_with_trailer`, `buses`, `agricultural_tractors`. The classes of the two editions are kept as printed: a sum of
cars and minibuses for 2025 is never computed. The edition is the period: 1 January of its first year (2020 for GPR
2020/21, 2025), frequency A, the edition as period label.

**Geography and breakdown.** The area is the voivodeship the file states for the section ("Nr woj.", the TERYT
code), through the source's static rows of the map; a code without a Gold area would stay `_X` with its code. The
breakdown is `{"road": <road number>, "section": <section number, 5 digits>}`, with the road number and the section
name as label: a section is a point of the census, not a total, and no row is a sum over sections (the curated network
means are zohelo calculations and stay in `build_gddkia_gpr`). The road number is part of the key so that a section
number GDDKiA gives to another road in a later edition does not continue the earlier section's series. GDDKiA does
not state that a section number keeps its stretch between editions (names match for about half of the sections that
keep road and number, often with changed spelling), so a series over both editions is a section key, not a certified
same stretch.

**Cells that are not plain observed values.** `-` (no measurement on the section; `value_status` `not_measured` in
Silver, no value) is no row, never 0. A published 0 stays 0. The length is the section's own attribute, which Silver
repeats on each vehicle-class cell; it is taken once per section from the `motor_vehicles` cell (one per section by
Silver's grain), not by row position. The 2020/21 national-roads erratum replaces its sections in Silver; those rows
are GDDKiA's later figures and load as `ok` like every other value.
