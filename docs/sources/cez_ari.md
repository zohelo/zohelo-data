# Centrum e-Zdrowia acute respiratory infections report (`cez_ari`)

**Built (1 Dec 2026, register PLS-039, #3479).** Centrum e-Zdrowia (CeZ, dane.gov.pl institution 51) publishes dataset
3413, "Raport o poradach ambulatoryjnych udzielonych z powodu ostrych infekcji układu oddechowego": medical events in
outpatient care reported for acute respiratory infections (ARI) and all medical events, by ISO week, age group and
powiat. The dataset record states the licence "CC0 1.0". The register calls the values rates (what the report shows);
the file holds counts, and they are modelled as published.

Route (`ingestion/to_landing/cez_ari/`): the public API lists the dataset's resources
(`https://api.dane.gov.pl/1.4/datasets/3413/resources`, no key, one request at a time, 3 s apart, bounded retries).
Four resources share the report's title: an XLSX and an HTML copy and two CSV files (Dev probe 46566716265, 1 Dec
2026). The entity `ari_powiat_weekly` is the CSV resource with the newest `data_date`: the file of 16 Sep 2024 (weeks
2022-35 to 2024-37), which holds every week of the 2023 file (2022-35 to 2023-52), so the older CSV is not landed. A
resource counts as CSV by its file URL (a regex that allows an encoded suffix such as `%3B%20size%3D1565`); two CSV
resources with the same newest date fail Landing; a resource id listed twice collapses when identical and fails
Landing otherwise. Version = Last-Modified; the file is downloaded only when its URL is not landed yet (each upload is
a new dated path). Restart unit: the one file. Declared weekly, but nothing was published after 16 Sep 2024: a
monthly run on the 28th makes one API request and downloads nothing until a new resource appears.

| entity | what | period | updates |
|---|---|---|---|
| `ari_powiat_weekly` | `lb_zdarzen_med_ari` (medical events for ARI) and `lb_zdarzen_med` (all medical events), by ISO week (`rok_tydzien`), season and season week, age group (18) and powiat (TERYT, 380) | 2022-35 to 2024-37 | frozen since 16 Sep 2024 |

Bronze `bronze.cez_ari_rows` (`ingestion/to_bronze/cez_ari/load.py`): one row per data row, the seven fields as
published text under the file's column names. The column names must be exactly the layout (`sezon;tydzien_sezonu;
rok_tydzien;grupa_wiekowa;teryt_pow;lb_zdarzen_med_ari;lb_zdarzen_med`, delimiter `;`); a row of another width,
another layout or an empty file rejects the file into `bronze.cez_ari_rejected_files`. UTF-8 (the 2023 file), else
Windows-1250 (the 2024 file); rows parsed by Arrow's CSV reader, every column as text.

Silver `silver.cez_ari_weekly`: one row per ISO week x age group x powiat, both counts as columns (unpivoted they
would be about 1.46 M rows). `week_start` is the Monday of the ISO week (D35). Two repairs of the 2024 file, each an
explicit rule with the published text kept beside it: powiat codes lost their leading zero (`201`), so a 3-digit
code is left-padded to 4 digits (`area_code_published` keeps the text; any other shape fails the completeness test);
a spreadsheet turned two age groups into dates, `05.wrz` = `5-9` and `paź.14` = `10-14` (`age_group_published` keeps
the text; any other label fails `accepted_values`). Counts as published; published zeros are kept; a cell that is not
an integer (none in the file; the source has no suppression marker) gets status `unparsed` and no value, never 0, and
fails the `accepted_values` test. Tests: the grain, closed lists (entity, frequency, the 18 age groups, statuses),
not-null keys and `raw_sha256`, every Bronze entity yields Silver rows, and `cez_ari_weekly_complete`: 4-digit powiat
codes, real ISO week labels, all 380 powiats and 18 age groups in every week with at most 10 of the 6,840 cells
absent, no missing week, ARI events never above all events, one file. Absent cells: the file lacks 6 of 731,880
cells (107 weeks x 380 x 18) in 5 weeks and holds no cell with 0 medical events, so a powiat x age group without any
event in a week presumably has no row; an absent cell stays absent in Silver and Gold, never 0.

Gold: no curated stage. Weekly series have no curated fact model (playbook "Time"; D35 (4)), so the source goes to Gold
only by rule, through `gold.observations` (section "Gold by rule"). Unit `medical_events` (new, count, decimals 0). No
KPI, no `kpi_v2_map` row and no KPI metric until a weekly fact model exists (an architect question).

## Gold by rule

The source's rules for the per-block Gold load (`gold.observations`, D35; the shared design is
[gold-coverage.md](../gold-coverage.md)); stage `warehouse/entity/gold_cez_ari_build.sql`, one block, the Silver
table `cez_ari_weekly`.

**Measure key.** `cez_ari:cez_ari_weekly:medical_events:ari_events@W`, one measure: `lb_zdarzen_med_ari`, medical
events reported for acute respiratory infections (the report's outpatient consultations), frequency W, `date_key` =
the ISO week's Monday, `period_label` as published (`2024-02`). All medical events (`lb_zdarzen_med`) stay in Silver
only (both counts would double the rows). Breakdown `{"age_group"}`, 18 groups as published; no all-ages total is
derived (`is_total` false everywhere). Geography: the 4-digit code → powiat through the source's rows of
`gold_stage.map_geography` (`poc_geography__cez_ari`: `left(terc_code, 4)` of `geo`), lookup `geo_map`; a code the map does
not know stays `_X`.

**Cells.** Counts as published, published zeros kept; a cell with Silver status `unparsed` (none in the file) has no
value and no Gold row; a cell the file lacks has no row; nothing is 0-filled.

Left out: the XLSX and HTML copies (the same report), the 2023 CSV (contained in the newest file).

Dev trial 46569942917 (1 Dec 2026, Landing to Silver): 1 file, 25.2 MB (Windows-1250), and a second run downloaded
nothing; 731,874 Bronze rows (= the file's data lines), 0 rejected, a second load appended nothing; no empty field and
no non-numeric count. Silver `cez_ari_weekly` 731,874 rows: 107 weeks (2022-35 to 2024-37, Mondays 2022-08-29 to
2024-09-09), 380 powiats (91 codes padded from 3 digits, 175,265 rows), 18 age groups (`05.wrz` → `5-9` 40,660 rows,
`paź.14` → `10-14` 40,659 rows), every count `ok`, 7,463 published zeros of ARI events and none of all events, ARI
events never above all events, 6 absent cells (2023-08, 2023-18 twice, 2024-01, 2024-11, 2024-20); 20 tests, 0
failures.

Dev trial 46581197437 (1 Dec 2026, final code): the same Landing, Bronze and Silver numbers (second Landing run 2 s and
no download, second Bronze load appended nothing, 20 Silver tests, 0 failures); Silver written to a scratch table and
put through `warehouse/observations.py` (`--trial`): 1 block built, result `complete`, 731,874 rows (= the Silver rows
with status `ok`), 6,840 series, 1 measure (`@W`, unit `medical_events`), 0 duplicates by series_key x date_key, every
`date_key` a Monday (2022-08-29 to 2024-09-09), 380 of 380 powiat codes matched, 0 rejected, 7,463 published zeros,
coverage 100 %. Values (sums of the published cells): Poland's peak week 2022-51 with 1,122,622 ARI events, the
lowest 2023-35 with 82,800; week 2024-02 536,872, Warszawa (1465) 27,231 over 18 age groups; the largest cell 9,747
(Warszawa, 2022-49, age 0-4).

Licence: `cc0_cez_ari`, open. The dataset record 3413 on dane.gov.pl states license_name "CC0 1.0" (read through the
API in Dev probe 46403991867, 30 Nov 2026). Attribution given anyway: "Źródło: Centrum e-Zdrowia, dane.gov.pl".
