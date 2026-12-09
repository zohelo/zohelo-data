# WTO Stats: OECD-WTO Balanced Trade in Services (`wto_stats`)

**Built (27 Nov 2026, register GL-020, #3317).** Route: the WTO page "Bulk download of select statistics"
(`https://www.wto.org/english/res_e/statis_e/trade_datasets_e.htm`, robots.txt allows it) links the BaTIS BPM6 ZIP
at a fixed URL, `…/daily_update_e/OECD-WTO_BATIS_data_BPM6-1.zip` (534 MB, Last-Modified 25 Nov 2026), landed through
the shared `bulk_file` pattern; version = Last-Modified, an unchanged file is not written again. The ZIP holds the
bulk CSV (3.1 GB, 52,096,926 rows: 202 reporters × 203 partners × exports and imports × 31 EBOPS 2010 items ×
2005-2025), the codes workbook and the methodology PDF. Entity: `batis_bpm6`; restart unit: the ZIP.

Bronze (`ingestion/to_bronze/wto_stats/`): `bronze.wto_stats_batis` keeps the CSV rows with Poland as reporter or
partner and those of the country-group reporters (World, EU, EU extra-trade), every value as text, DuckDB on the
extracted CSV (the load annotation states rows read and kept); `bronze.wto_stats_batis_codes` keeps every cell of the
codes workbook (Dev trial 45935187389: 523,466 of 52,096,926 rows kept, 842 workbook cells). An unknown member, CSV header or workbook header rejects the file. Silver:
`silver.wto_stats_services_trade` (grain reporter × partner × flow × item × year; reported, final and balanced values
side by side, the final value's methodology code and label; labels from the workbook, which does not list the
codes R_OECD, E3 and E4 that 3,215 rows carry). 2005-2025, release November2026. Gold: `gold_stage.build_wto_stats`,
block `batis`: Poland as reporter, every partner (breakdown; World `WL` is the total), total services and the twelve
EBOPS main items, exports and imports, final and balanced values as separate measures, in millions of US dollars as
published (`USD_MN` → `mln_usd`; 218,972 rows, 52 measures, 203 partners). Status: final values reported by the reporter (`R_*`) are `ok`, aggregated ones
(`A`) `flagged`, estimated or modelled ones and every balanced value `estimated`. KPIs: `exports_services` (next to
UNCTAD) and `imports_services` (new, draft), final value with the World.

Left out of the curated block: Poland as partner, the group reporters, sub-items, derived items and reported values
(all in the per-block Gold tables since #3512, see below). Not loaded at all: the frozen BPM5
BaTIS (2017); TiSMoS (services by mode of supply, the next selection); the Timeseries API (key required). Refresh full
(D32): one file replaced about once a year. Schedule: monthly, the 16th, 04:45 UTC.

Terms: WTO "Copyright and permissions" (https://www.wto.org/english/info_e/copyrights_permissions_e.htm): "This site
and its contents are the copyright of the World Trade Organization."; material "can be reproduced for non-commercial
purposes provided attribution is given to the WTO and the WTO is informed. Commercial use of materials from the
website requires written permission from the WTO." No terms for the data files; BaTIS is a joint OECD-WTO dataset.
Licence `unresolved`: internal only.

**Full coverage (#3512, owner decision O36):** every published value of `silver.wto_stats_services_trade`, every
reporter × partner × flow × EBOPS 2010 item × year Bronze keeps, each of the reported, final and balanced values, goes
to the per-block Gold tables (`gold.wto_stats_observations`, `_series`, `_measures`, `_geography`; activity
`gold.observations`, D35; rule under "Gold by rule" below). The curated `build_wto_stats`, its KPIs and the published
layer are unchanged; each of its rows is a row of the new tables with the same value. Dev trial 46615545137
(production Silver, release November2026, 1 Dec 2026): 1,127,312 rows, every non-null value of the 523,466 Silver
rows (80,380 reported, 523,466 final, 523,466 balanced), 55,876 series, 178 measures, 2005-2025; 0 duplicates by
series_key x date_key, 0 rejected; 200 reporter codes matched (World included), 4 kept as `_X` (`EU`, `PAL`, `888`,
`YU`: 10,464 rows); 199,096 published zeros kept as 0; all 218,972 curated rows found with the same value and status.
Poland's services exports to the World, 2024: 118,289.1 reported, 117,914.9 final, 108,855.4 balanced (USD million).

## Gold by rule

The source's rules for the per-block Gold load (`gold.observations`, D35; the shared design is
[gold-coverage.md](../gold-coverage.md)). The Silver table is one block (`wto_stats_services_trade`); its stage is
`warehouse/entity/gold_wto_stats_build.sql`.

**Measure key.** `wto_stats:wto_stats_services_trade:USD_MN:<flow>.<item>.<value kind>@A`: flow `X` (exports) or `M`
(imports); item the EBOPS 2010 code as BaTIS publishes it (`S` total services, `SA` … `SL`, the sub-items such as `SC1`
or `SJ3`, the derived items `SOX`, `SOX1`, `SPX1`, `SPX4`); value kind `reported` (the figure the reporter published),
`final` (the reporter's series after the OECD-WTO estimation) or `balanced` (the balanced matrix, an estimate that
reconciles both partners' figures). The three kinds are different figures and are never combined or preferred one
over another. Unit `USD_MN` (millions of US dollars, as published; `unit_map` → `mln_usd`). The year is the period
(1 January, frequency A).

**Geography and breakdown.** The area is the reporter, by ISO2 through the source's static rows of the map; BaTIS'
World `WL` is `WB:WLD`. The partner is the breakdown, `{"partner": "<BaTIS code>"}`, with the partner name as label;
the partner World `WL` is the total (`is_total`). A sum over partners or items is never computed here: BaTIS publishes
the World and the parent items itself.

**Areas.** BaTIS' other groups as reporters (`EU`; `GEU` EU extra-trade and `ROW` rest of the world if Bronze ever
keeps them) and any code without a Gold country (`PAL`, `888`, `YU` in the November 2026 release) stay `_X` with their
code. The EU is not mapped to a Eurostat aggregate because the file does not state
its composition per year. Partners are not mapped: they are breakdown codes.

**Cells that are not plain observed values.** A value the file does not hold is no row (Silver keeps it null;
`reported_value` is empty wherever the reporter published nothing); nothing is 0-filled. A published zero stays 0
(final values with code `E0`, "estimated as negligible/zero", are estimated zeros the file states). Status: reported
values `ok`; final values with a reported methodology (`R_*`) `ok`, aggregated ones (`A`) `flagged`, estimated or
modelled ones (`E*`, `M*`, `W0`) `estimated`; every balanced value `estimated` (the curated stage's rule). A year after
the release year would be a projection and is not loaded (none in the November 2026 release, 2005-2025).
