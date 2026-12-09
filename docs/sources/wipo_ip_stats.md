# WIPO IP Statistics, patents and industrial designs by office and origin (`wipo_ip_stats`)

**Built (26 Nov 2026, register GL-032, #1262).** Route: the bulk ZIPs linked from
`https://www.wipo.int/en/web/ip-statistics`, declared as two files of the shared `bulk_file` pattern (no extractor
code) and found on that page by file name (`url_from`), because their paths change with releases:
`wipo-data-patent-indicators.zip` (entity `patent_indicators`) and `docs-en-wipo-data-design-indicators.zip`
(`design_indicators`). The interactive Data Center (`www3.wipo.int`) is disallowed for all agents by its robots.txt
and is never used. Entity = one ZIP; version = its Last-Modified (the files on the page date from 11 April and
21 June 2024); a copy lands only when its SHA-256 changed; restart unit one ZIP.

- Bronze `bronze.wipo_ip_stats_counts` (`ingestion/to_bronze/wipo_ip_stats/load.py`, DuckDB CSV reader): one row per
  CSV row (`year,office,origin,tec_id|class_id,count`, values as text) and one per technology field of
  `patent_technology_field_names.xlsx` (sheet `technology_fields` by name). A ZIP with another member set, another CSV
  header or a names workbook of another shape is rejected into `bronze.wipo_ip_stats_rejected_files`.
- Silver: `silver.wipo_ip_stats_patent_publications` and `silver.wipo_ip_stats_patent_grants` (office x origin x
  technology field x year; 35 WIPO fields and 0 Unknown, field names from the ZIP) and `silver.wipo_ip_stats_designs`
  (design counts in applications and registrations, measure x office x origin x Locarno class x year). Codes as
  published: ISO 3166-1 alpha-2 offices and origins, regional offices (EP, EM, EA, AP, OA, GC, BX), historical codes
  (CS, YU, DD, AN) and `**` (not stated). The files have no zero, missing or flagged cells. 2000-2022.
- Gold block `gold_stage.build_wipo_ip_stats` (`warehouse/macros/sources/wipo_ip_stats.sql`, blocks `patent_publications`,
  `patent_grants`, `design_applications`, `design_registrations`): each count by filing office (summed over applicant
  origins) and, as a separate measure, by applicant origin (summed over offices), per technology field or Locarno
  class; patents also as the total of the fields. Designs get no total: the design files hold only the offices that
  report by class (the Polish office has at most 61 designs a year in applications before 2018), so a sum is not an
  office total. Offices that are not countries, historical codes and `**` map to `_X` with their code kept (Dev trial
  45875926273: 15,168 of 375,863 rows; `**`, EA, EP, AP, YU, BX, OA, EM, CS, GC, DD, EU). KPIs (draft, own
  concepts, because a sum of technology fields is not the office's own annual total):
  `patent_grants_filing_office`, `patent_grants_applicant_origin`.
- Schedule: monthly, the 19th at 05:35 UTC (WIPO updates the files once a year at most; O46). Refresh full (D32).
- Licence: restricted. WIPO IP Statistics Data Center conditions of use
  (`https://www.wipo.int/en/web/ip-statistics/about`): "By using WIPO's statistical data, users agree not to republish
  or commercially re-sell WIPO's statistical datasets."; written work cites "WIPO Statistics Database" as the source.
  `source.csv` licence key `unresolved`: the data stay internal (licence gate); derived analysis citing the source is
  allowed. Attribution: "Source: WIPO Statistics Database, <download date>."
- Left out: patent applications (not in the patent ZIP; only on the Data Center), the trademark ZIP (class counts by
  Nice class, 2.4 M rows per file: above the 1 M ceiling of a full-rebuild model, needs an incremental design, D28),
  `wipo_ip_historical_data.zip` (pre-1980, PCT 1985-1999), `ipc_technology.xlsx` and the top-applicant workbooks.
- **Full coverage (#3493, owner decision O36):** every published count of the three Silver tables, every filing
  office x applicant origin x technology field or Locarno class x year, goes to the per-block Gold tables
  (`gold.wipo_ip_stats_observations`, `_series`, `_measures`, `_geography`; activity `gold.observations`, D35; rule
  under "Gold by rule" below). The curated `build_wipo_ip_stats`, its KPIs and KPI metrics stay the KPI layer and
  are unchanged; each of its rows is a sum of rows of the new tables. Dev trial 46588801932 (production Silver,
  1 Dec 2026, files of 11 April and 21 June 2024): 1,497,467 rows, every Silver row (publications 663,584, grants
  428,490, designs in applications 202,802 and in registrations 202,591), 253,098 series, 4 measures, 2000-2022;
  0 duplicates by series_key x date_key, 0 rejected; 140 office codes matched, 11 kept as `_X` (EP, `**`, EM, EA,
  AP, OA, BX, YU, GC, CS, DD: 216,486 rows); all 375,863 curated rows equal the sums of the new rows by office or
  origin, class and year. Poland as office, 2022: 3,316 publications, 2,222 grants, 876 and 796 designs.

## Gold by rule

The source's rules for the per-block Gold load (`gold.observations`, D35; the shared design is
[gold-coverage.md](../gold-coverage.md)). Each Silver table is one block (`wipo_ip_stats_patent_publications`,
`wipo_ip_stats_patent_grants`, `wipo_ip_stats_designs`); one stage reads all three,
`warehouse/entity/gold_wipo_ip_stats_build.sql`.

**Measure key.** `wipo_ip_stats:<table>:<unit>[:<measure>]@A`: `wipo_ip_stats:wipo_ip_stats_patent_publications:publications@A`,
`wipo_ip_stats:wipo_ip_stats_patent_grants:grants@A`, `wipo_ip_stats:wipo_ip_stats_designs:designs:applications@A`
and `…:designs:registrations@A`. Units as in the curated stage (`publications`, `grants`, `designs`: the design
count, not the number of applications), each with a `unit_map` row of the source. The year is the period (1 January,
frequency A).

**Geography and breakdown.** The area is the filing office (the office that received the filing), by ISO2 through the
source's static rows of the map. The applicant origin and the class are breakdowns, codes as published:
`{"applicant_origin": …, "technology_field": "<0-35>"}` for patents, `{"applicant_origin": …, "locarno_class":
"<0-32>"}` for designs. The files publish no total of either dimension, so no series is a total (`is_total` false);
the sums by office, by origin and over the technology fields are the curated block's. A sum of design rows is not an
office's design total: the design files hold only the offices that report designs by class. Names of breakdown codes
are not stored per series (gold-coverage decision 7); the technology field names stay in Silver.

**Areas.** Regional offices (EP, EM, EA, AP, OA, GC, BX), historical codes (CS, YU, DD, AN), other codes without a Gold
country and `**` (not stated) have no Gold country and stay `_X` with their code. Origins are not mapped: they are
breakdown codes.

**Cells that are not plain observed values.** The files have no zero, missing or flagged cells: every value is a
published count of at least 1, status `ok`. A row without a count or a year (null in Silver: a cell of another
shape) is no row; nothing is 0-filled.
