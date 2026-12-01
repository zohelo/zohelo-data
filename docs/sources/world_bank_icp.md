# World Bank International Comparison Program (ICP) (`world_bank_icp`)

**Extraction (2 Nov 2026).** ICP has no bulk feature: DataBank publishes no bulk file for it
(`ICP_CSV.zip` and `ICP_2021_CSV.zip` return 404) and the ICP pages link only DataBank views. The
route is the World Bank API v2, source 90 (ICP 2021), tested for a full load by a Dev probe:
48 series, 1,182,384 observations, about 380 MB of JSON at 50,000 records per page. The
declaration `world_bank_icp.yaml` uses its own extractor (`ingestion/to_landing/world_bank_icp/`):
entity = one series for every economy and year
(`/v2/sources/90/country/all/series/<id>/time/all?format=json&per_page=50000`, one file per
page when a series is larger), version = the source's `lastupdated` date, so a series is
downloaded again only when the World Bank updates ICP. Restart unit: one series. Licence CC BY
4.0 (register GL-011). A series page can take minutes to generate when the API has no cached copy (prod run
43157799551): 7-minute timeout, six retries with backoff; a series that still fails is recorded and the
others still land, the run ends red and the next run fetches the missing series.

**Bronze and Silver (11 Nov 2026, #2736).** Bronze `bronze.icp_observations`
(`ingestion/to_bronze/world_bank_icp/`, shared loader `bulk_bronze.py` over the series folders in
Landing): one row per record with a value, the codes and labels of Country, Classification, Series and
Time, the value as the exact JSON number text. Silver `silver.icp_observations`. 231,174 observations,
207 economies and benchmark groups (ECB, HIB, LIB, LMB, UMB, WLD; no EU aggregate), 48 series × 17
classifications (expenditure in LCU and US$, PPP, per capita PPP, price level index world = 100, …),
2017–2023 (Dev trial 43085820597). Archive retention: newest version only (Bronze is the lean copy, #2523). A page with unchanged bytes under a new `lastupdated` is landed again with that version's receipt, so the series becomes current without repeated downloads. Monthly check, the 7th at 02:50 UTC (#1096; two catalogue requests while unchanged).

## Gold by rule

The source's rules for the per-block Gold load (`gold.observations`, D35; the shared design is
[gold-coverage.md](../gold-coverage.md)).

**Measure key.** `world_bank_icp:icp_observations:<classification>:<series>@A`: the classification (CN, PPPGlob,
PCAP.PP, PX.WL …) is measure and unit at once, the series the expenditure category, as in the curated stage; no
breakdowns.

**Cells that are not plain observed values.** World Bank Findex, ICP and WGI: a cell without a number (empty, `NA`,
`..`: no value in Silver) is not loaded, nor a value that is not a finite number, nor a year after the year of the
version (a projection; none of the three publishes one). ICP surveys the benchmark years 2017 and 2021; every other
year of ICP 2021 is filled between and around them and has status `estimated`, never `ok`.
