# GDOŚ Central Register of Nature Protection Forms (`gdos_crfop`)

**Built (Dec 2026, register PL-ENV-017, #3662).** Route: GDOŚ's own CRFOP exports on dane.gov.pl, dataset 471
"Centralny Rejestr Form Ochrony Przyrody" (https://dane.gov.pl/pl/dataset/471, CC0 1.0): one workbook per form of
nature protection, titled "Centralny Rejestr Form Ochrony Przyrody - <form>", stored on api.dane.gov.pl (named .xls,
XLSX inside). Exports of 30 Sep 2019, 13 May 2022, 9 Feb 2024 and 4 Feb 2026; the newest has eight forms, 43 kB to
1.3 MB each (Dev probes 48405292337, 48406335213, 9 Dec 2026).

The GDOŚ hosts refuse GitHub runners (sdi.gdos.gov.pl, bankdanych.gdos.gov.pl: HTTP 403) and are never requested; the
register's earlier leads, datasets 175 and 485, hold only links to natura2000.gdos.gov.pl (no DNS) and
geoserwis.gdos.gov.pl (Dev probe 48404896571). Not in dataset 471, so not loaded: geometries, nature monuments, Ramsar
sites, ecological corridors and the BDZP species records.

`ingestion/to_landing/gdos_crfop/` reads the dataset's resource list once per run from the public API
(`/1.4/datasets/471/resources`) and lands the newest workbook of each form (by the resource's `data_date`) whose URL is
not landed yet, through the shared bulk_file pattern, 3 s apart. Entity = form (`natura2000_sites`, `national_parks`,
`landscape_parks`, `nature_reserves`, `protected_landscape_areas`, `documentation_sites`, `nature_landscape_complexes`,
`ecological_sites`); version = Last-Modified; restart unit: one file. Older exports are not landed. A form missing from
the dataset fails the run; a new form title is a warning (it needs a row in `FORMS` and a Bronze check).

Bronze `bronze.gdos_crfop_rows` (`ingestion/to_bronze/gdos_crfop/load.py`): row 1 holds CRFOP's field names, then one
row per legal act of a form; the form's first row carries its attributes, the following rows only further acts. One
Bronze row per sheet row, every published column as text. An unknown or repeated column, a missing required column, a
first data row without `fop_id` or a `fop_id` without `inspire_id` rejects the file
(`bronze.gdos_crfop_rejected_files`).

Silver `silver.gdos_crfop_protected_areas`: one row per form (`fop_id`; `inspire_id` unique too), with the Natura 2000
site code, type, name, the column `archiwalny` as published text (`archiwalny_flag`; undocumented, not "archived": every national park reads `t`), creation date,
area (ha; published 0.0000 on 96 forms, loaded as NULL), supervising body, form-specific attributes, the number of
legal acts and the newest act publication date. Boundary descriptions, protection goals and act texts stay in Bronze.
The 10 Natura 2000 sites with a PLC code (both directives) are two forms each, so the site code is not unique.

Dev trial 48410499094 (9 Dec 2026, export of 4 Feb 2026): 8 files, 3,092,363 bytes; 31,593 Bronze rows, 0 rejected;
second Landing and Bronze runs wrote nothing. 11,362 forms (0 duplicate or null `fop_id`/`inspire_id`): ecological
sites 7,647, nature reserves 1,677, Natura 2000 sites 1,016 (1,006 codes), protected landscape areas 406,
nature-landscape complexes 277, documentation sites 190, landscape parks 126, national parks 23; created 1932-06-01 to
2026-02-03 (4 without a date); 4,342 without a name (4,336 of them ecological sites).

Gold: dimension `gold.dim_gdos_crfop_protected_area` (Kimball target, docs/model.md), surrogate key `protected_area_sk` (poc_sk, D52), natural key `crfop_inspire_id`, with `crfop_fop_id` and `natura2000_site_code`
(official identifiers in `ops/gold_shape.yaml`). No geography key: the export names no administrative unit.

Schedule: monthly, the 21st at 05:40 UTC (irregular exports, one API request and no download when nothing is new).
Refresh full (D32). Terms: CC0 1.0 (licence row `cc0_gdos_crfop`); show with the data that the map data are not a
legal determination of the boundaries.
