# UNECE Statistical Database (PXWeb) (`unece`)

**Built (11 Nov 2026, register GL-038).** No bulk feature: the database (PXWeb 2015) does not serve
its PX files, and its PXWeb API v1 (`https://w3.unece.org/PXWeb2015/api/v1/en/STAT`) answers data only
to POST queries. `ingestion/to_landing/unece/` therefore lists the tables of the economic statistics
folder `20-ME` (macroeconomic overview, national accounts, labour force and wages, price indices,
industrial production, external economic relations, globalization) and queries each whole as JSON-stat
2.0; a table above the API cell limit (HTTP 403) is queried per value of its first variable and lands
as entities `<table>__p<value code>` (Silver keeps only the newer of the whole and part shapes). Version = the table's `updated` time (the API restamps tables daily, so the
SHA-256 decides whether a copy is written). One request at a time with a 4 s pause: the API answers
bursts with 429. Bronze: `bronze.unece_observations` (the generic SDMX format of the OECD onboarding:
variable codes as series_key (`|`-separated), period label, value and status) and `bronze.unece_codes` (variable and
value labels per file). Silver: `silver.unece_observations` (codes and labels as JSON, area = the
Country variable: M49 codes and aggregates such as E27 = EU-27); Silver is incremental per table (D44, #2833): a
build replaces only the tables (whole or all their parts) with a new copy. Terms: UNECE copyright notice (free
reuse incl. commercial, acknowledge UNECE), licence row `unece_terms`. Weekly Monday check. Restart
unit: one table.
Gold (#2861, #2885): `gold_stage.build_unece` — nine of the 29 tables, the measures of macro `poc_unece_measures`
(`warehouse/macros/sources/unece.sql`): unemployment rate (annual, monthly), consumer and producer price indices
(annual, quarterly), gross average monthly wages, industrial production, population and employment, exchange
rates and PPPs (annual), total employment (quarterly), for the 56 countries, the EU-27 and the euro area; additional
source of KPIs `unemployment_rate`, `unemployment_rate_monthly_sa`, `cpi_annual_rate`, `ppi_annual_rate`,
`industrial_production` and `population`. The other 20 tables (about 2.3 million rows: GDP by expenditure and
activity, the overviews, monthly prices, exchange rates and industrial production) are outside this curated
selection and reach Gold with the per-block full coverage (D35, docs/gold-coverage.md). `tests/unece_measures_match.sql` fails when a built table's codes change.

## Gold by rule

The source's rules for the per-block Gold load (`gold.observations`, D35; the shared design is
[gold-coverage.md](../gold-coverage.md)).

**Measure key.** `unece:unece_observations:_Z:<table id>[:<codes>]@<freq>`: the value codes of every variable other
than the area define the measure; frequency from the period (`1990`, `2025Q2`, `2025M07`); unit `as named` (the
value labels). The UNECE groupings (CIS, CWG, EAEU, ECE, NA, ST7) stay `_X`.

**Cells that are not plain observed values.** ILOSTAT, UNECE: a period that had not ended on the day of the file's
version is a projection or an incomplete period and is not loaded (the ILO aggregates carry years ahead). A 0 in a
series whose value labels name no rate, growth, change, per cent or balance (an index, a level, an exchange rate) is
a value below the printed precision or a cell without a value and is not loaded, as in the curated stage; a rate of
0 is kept.
