# GUS NSP 2021 census tables (`gus_nsp2021`)

**Built (12 Nov 2026, register PLS-005, #2897).** One-off census: the final-results pages link one XLSX of tables per
theme at fixed `/download/` URLs, declared as files of the shared `bulk_file` pattern (no extractor code): themes
`ludnosc_stan_struktura`, `rynek_pracy` and `warunki_mieszkaniowe` (housing, #2921). Entity = one workbook, version = download time when the SHA-256 changed,
restart unit one file. Bronze `bronze.gus_nsp2021_cells` (`ingestion/common/gus_publications.py`); Silver
`silver.gus_nsp2021_tables` with the curated tables found by title and header (`warehouse/macros/gus_tables.sql`):
population 2011 and 2021 (total, urban, rural, urban share) and census activity, employment and unemployment rates by
voivodeship. Gold block `census_2021` (annual, census year as period), registered in
`warehouse/macros/sources/gus_nsp2021.sql`; census values are benchmarks and are not added to the population or
unemployment KPIs; KPI `urban_population_share` (draft).

**Housing (#2921).** Block `housing_2021` from the housing workbook: TABL. 1 (inhabited dwellings, rooms, useful floor
area in m², population in dwellings) and TABL. 2 (average rooms and persons per dwelling, persons per room, useful
floor area per dwelling and per person), censuses 2011 and 2021, Poland and voivodeships. Both tables print an area's
label with the 2011 row and only the year on the 2021 row below; the `carry` option of
`warehouse/macros/gus_tables.sql` gives that row the area of the label above (never the label of an urban or rural
row). Poland is the row "OGÓŁEM TOTAL". Table notes: 2011 in the administrative division of 1 January 2011, 2021 of
31 March 2021; TABL. 2 excludes dwellings with an undetermined number of rooms. KPIs `floor_area_per_person` and
`persons_per_room` (draft). Left out: the urban and rural rows under each area (a breakdown the shared macro does not
read yet), the "2011=100" index rows (derived), dwelling tables 3 to 16 (structure by rooms, floor area, installations,
ownership, legal title, construction period) and the 13 building tables.

Quarterly check. Licence: GUS terms (source given; commercial reuse not addressed).
