# Fetching: baseline requirements (draft)

Module: how source data is downloaded and stored in Landing. Scope: `ingestion/to_landing/` (including the shared
`patterns/`), and the family and write helpers `ingestion/common/{landing_write,gus_publications,report_lists}.py`.
Loading into Bronze, and the Archive and retention steps that run after it, belong to the loading module. The
definition of a source is in `../source-definition/`.

Tags and "Enforced by" as in `../source-definition/requirements.md`. Counts are in `inventory.md` and `gaps.md`;
they come from reading the code, not from running it. No extractor was run for this audit.

## FE-01 Three steps per source `observed`
- Given a source
- When its fetching runs
- Then `landing.inspect` compares Landing with the provider, `landing.extract` downloads what is missing or changed and `landing.verify` checks what was stored

Evidence: `run.py` `ORDER` and `implemented()`, `ingestion/to_landing/patterns/bulk_file.py` `main()`. Enforced by:
`run.py plan` (a listed step must be implemented). All 148 declarations list the three steps (checked by script, 23 Dec 2026).

## FE-02 Raw files in one layout with a receipt `observed`
- Given a downloaded file
- When it is stored
- Then it lands under `01_landing/<source>/<snapshot|delta>/<data|metadata>/<entity>/<version>__<ingested>.<ext>`
- And a receipt written after it records SHA-256, size, source URL and both times

Evidence: `docs/landing.md` "Layout", `bulk_file.py` `put_landed()`. Enforced by: `landing.verify` (per source) and
`bronze.verify`.

## FE-03 Exact bytes, with declared reductions `observed`
- Given a provider's file
- When it is stored
- Then the bytes are the provider's own
- And where a declaration or a recorded decision says so, only the allowed part is stored (news headlines, OpenStreetMap tag counts)

Evidence: `docs/landing.md`, `bulk_file.py` `reduce_file()`, decision O49, `docs/topics.md`. Enforced by: nothing.

## FE-04 Nothing is overwritten or stored twice `observed` + `inferred`
- Given a file already in Landing
- When the provider's bytes are unchanged
- Then nothing new is written
- And changed bytes land as a new version beside the old one

Evidence: `bulk_file.py` `load_file()` (compares the newest SHA-256, then writes a key with the download time);
`ingestion/common/landing_write.py` `put_new()` (refuses a key with other bytes). Enforced by: the storage client
(`ingestion/common/r2.py` `create_only_landing`): every write under `01_landing/` is create-only, so R2 refuses an
existing key. The one deliberate rewrite (`reduce:` in `bulk_file.py`) names the version it replaces (`IfMatch`).

## FE-05 Every write is checked `observed`
- Given an upload
- When it finishes
- Then size and SHA-256 of the stored object are compared with the download and a difference fails the run

Evidence: `bulk_file.py` `put_landed()`, `landing_write.py`. Enforced by: code.

## FE-06 Polite, identified access `observed` (rule) + `inferred` (coverage)
- Given a request to a provider
- When it is sent
- Then it carries the platform's User-Agent, requests run one at a time within the provider's limits
- And a refusal by robots.txt, bot protection or TLS is not gone around

Evidence: `docs/playbook.md` step 1, decision O44, `bulk_file.py`, `report_lists.py` `Reader`. Enforced by: nothing.
The User-Agent text is defined 20 times in the code, in four variants (`observed`). 5 sources check robots.txt
automatically (`observed`); for the others the check, if any, was done once by a person or agent (`inferred`).

Owner, 22 Dec 2026 (`confirmed`): sources that read web pages check robots.txt automatically. Done: `reads_pages: true` in
the declaration makes Landing check every request (`ingestion/common/robots.py`, #3716).

## FE-07 Failures are bounded and visible `observed`
- Given a failed request
- When the error is temporary (network, 408, 429, 5xx)
- Then it is retried a limited number of times
- And any other 4xx fails at once and the run reports it

Evidence: `bulk_file.py` `download()` (`RETRIES`, `RETRY_STATUSES`), `report_lists.py` `Refused`. Enforced by: code.
Own extractors each implement this themselves; their retry rules were not compared (`observed`: not checked).

## FE-08 Secrets by name only `observed`
- Given a provider that needs a key or login
- When the source is declared and run
- Then the value comes from a `SOURCE_*` environment variable and never from the repository

Evidence: `ingestion/to_landing/ceidg/extract.py`, `gus_bdl/api.py`, the secret scan in the `check` job. Enforced
by: secret scan.

## FE-09 Manual drops `observed`
- Given a provider that refuses the runners
- When the owner downloads the files and uploads them to the drop folder
- Then they are landed in the normal layout without contacting the provider

Evidence: `docs/landing.md` "Manual drops", `patterns/manual_drop.py`, decision D43. Enforced by: code.

## FE-10 Shared pattern before own code `observed`
- Given a new standard source
- When it is built
- Then it needs only its declaration and register entry, on a shared pattern

Evidence: `docs/landing.md` "Common ingestion framework" (stated goal), `patterns/bulk_file.py`. Today 67 of 148
sources use it and 81 have their own code; `put_new` is written 9 times (`observed`). Enforced by: nothing.
Owner, 22 Dec 2026 (`confirmed`): this applies to new sources and to sources being changed.
The design text still says every source has its own extractor (`observed`: out of date).

## Further shared behaviour (audit 2, 23 Dec 2026)

## FE-11 Download retries of the shared pattern `observed`
- Given a shared-pattern download
- When it fails with a network error, 408, 429, 5xx or a bad file
- Then it is tried up to 4 times with a growing pause (attempt number times `wait`)
- And another 4xx fails at once; a declaration may set its own retries, timeout, pause and User-Agent

Evidence: `ingestion/to_landing/patterns/bulk_file.py` `download()`.

## FE-12 File format is checked before landing `observed`
- Given a downloaded file with a declared format
- When it is checked
- Then zip, gzip, 7z, json and pdf must be readable as that format; a HTML page served as JSON fails at once
- And `raw` is not checked

Evidence: `ingestion/to_landing/patterns/bulk_file.py` `check_format()`.

## FE-13 Inspect without download `observed`
- Given a shared-pattern source
- When `landing.inspect` runs
- Then each file is probed by HEAD (GET headers when HEAD is refused or `probe: get`) and compared with what Landing holds; nothing is written

Evidence: `ingestion/to_landing/patterns/bulk_file.py` `probe()`, `main()`.

## FE-14 Stable page, moving file `observed`
- Given a file declared with `url_from`
- When its URL is resolved
- Then the first or last link of the page matching the pattern is used; no matching link fails

Evidence: `ingestion/to_landing/patterns/bulk_file.py` `resolve_url()`, `page_links()`.

## FE-15 Refused or missing files fail the run `observed`
- Given a declared file that cannot be fetched
- When the source run ends
- Then the step exits with an error, unless the source runs with `missing_ok`, where a 4xx file is a warning

Evidence: `ingestion/to_landing/patterns/bulk_file.py` `main()`.

## FE-16 Reduction of earlier copies `observed`
- Given a `reduce:` declared after full copies were landed
- When Landing runs
- Then copies still in Landing are rewritten to the allowed part under the same key (only if unchanged since read) and their receipts updated

Evidence: `ingestion/to_landing/patterns/bulk_file.py` `reduce_held()`.

## FE-17 Manual drop selection `observed`
- Given files uploaded under `01_landing/<source>/manual/<YYYY-MM-DD>/`
- When `landing: extract` runs
- Then drops not yet landed are read oldest first and matched by the declared pattern
- And two matches in one folder, or an older drop than the newest landed with other bytes, is an error
- And a dropped file is deleted only after the Archive holds its bytes; unmatched files are reported

Evidence: `ingestion/to_landing/patterns/manual_drop.py`, decision D43.

## FE-18 robots.txt enforcement `observed`
- Given a source with `reads_pages: true`
- When a Landing activity sends a request
- Then the host rules are read first (RFC 9309, group `zohelo-data` else `*`); a closed path raises and is not requested
- And a 4xx for robots.txt means no rules; 5xx or 429 closes the host; redirects are checked hop by hop, at most 5
- And only `requests` calls are covered

Evidence: `ingestion/common/robots.py`, `run.py` (`robots.enforce()`), #3716, #3878.

## FE-19 An unreadable robots.txt stops the request `observed`
- Given a host that does not answer the robots.txt request (timeout, TLS error)
- When a page reader runs
- Then the error is raised to the caller and nothing else is requested; the robots read itself is not retried

Evidence: `ingestion/common/robots.py`; seen 22 Dec 2026 (alerts #3791, #3772).

## FE-20 Create-only writes with check `observed`
- Given an own extractor using `put_new`
- When it writes a Landing object
- Then a key holding other bytes is refused, the same bytes are a no-op, and the stored object is checked

Evidence: `ingestion/common/landing_write.py`.

## FE-21 Issuer report lists `observed`
- Given the KNF and GPW public report lists
- When Landing runs
- Then only list pages are read, one at a time with a 5 s pause, never a report or attachment; titles are not kept
- And a refusal or layout change stops; 3 failed days in a row stop the run
- And recent days are read again (8 days) and the backfill reaches 1 January of the previous year

Evidence: `ingestion/common/report_lists.py`, decision D40.

## FE-22 GUS publication editions `observed`
- Given a GUS publication series page
- When Landing runs
- Then each edition is one entity `<prefix>_<year>`; the newest edition is downloaded again and lands only when changed

Evidence: `ingestion/common/gus_publications.py`.

## FE-23 GTFS feeds keep every window `observed`
- Given a city GTFS feed
- When Landing runs
- Then each new download is kept as `<feed>_<first>_<last>` service dates; unchanged bytes are skipped; realtime feeds are not read
- And required files and columns are checked

Evidence: `ingestion/common/gtfs.py`.

## FE-24 Storage retries `observed`
- Given a throttled or failed storage request
- When PyIceberg or the storage client retries
- Then throttle and 5xx answers are retried with growing pauses up to the set number of attempts, then the run fails

Evidence: `ingestion/common/s3_retry.py`, `ingestion/common/r2.py`.

## FE-25 Receipts read once per process `observed`
- Given Landing receipts
- When several readers need them in one process
- Then each is fetched from storage once and then served from memory; both counts are reported

Evidence: `ingestion/common/r2.py` `read_receipt()` (#3133).

## FE-26 Results are annotated `observed`
- Given any activity
- When it finishes or fails
- Then counts and errors are published as run annotations (cut to about 4 KB) and a step summary

Evidence: `ingestion/common/report.py`, `run.py` `_annotate_crash()`.

## FE-27 One writer per source, on the Pipeline `observed`
- Given two runs of one source
- When they are started
- Then they do not run at the same time; a failed job opens or updates an alert issue

Evidence: `.github/workflows/pipeline.yml` (workflow owned by operations).


## Source-specific routes (`ingestion/to_landing/`)

One requirement per source package. The text is the package's own module description, so these are `inferred`: the code of each package was not read line by line.

## FE-28 arimr_payments route (PLS-034) `inferred`
- Given the declaration `ingestion/sources/arimr_payments.yaml`
- When its Landing activities run
- Then it behaves as described: ARiMR direct-payment statistics Landing activities (register PLS-034). ARiMR publishes no spreadsheet or open-data file of its programme statistics: the gov.pl page "Płatności bezpośrednie" (https://www.gov.pl/web/arimr/platnosci-bezposrednie2, linked from "Wdrażane programy i działania - dane liczbowe") lists one PDF report a month, "Dane wg stanu na <dd.mm.yyyy> r." (84 attachments, December 2017 to the newest month; Dev probes 43343134150 and 43345651745). Each report restates the cumulative figures of every campaign by voivodeship as of its date: applications for area payments, decisions granting them and the amount paid. The newest report holds the amounts of every campaign since 2004; a year-end report (31 December) also holds applications and decisions since 2004.

Evidence: `ingestion/to_landing/arimr_payments/__init__.py`.

## FE-29 barometr_zawodow route (PLS-030) `inferred`
- Given the declaration `ingestion/sources/barometr_zawodow.yaml`
- When its Landing activities run
- Then it behaves as described: Barometr Zawodów posters: Landing activities (register PLS-030). The national poster and the 16 voivodeship posters of every forecast year are declared in ingestion/sources/barometr_zawodow.yaml with ''years: {from: 2016, open: 2}'' and found on the year's publication page of the country or the voivodeship (''url_from''); Landing, receipts and versions are the shared bulk_file pattern's.

Evidence: `ingestion/to_landing/barometr_zawodow/__init__.py`.

## FE-30 cckp_era5 route (GL-036) `inferred`
- Given the declaration `ingestion/sources/cckp_era5.yaml`
- When its Landing activities run
- Then it behaves as described: CCKP ERA5 Landing activities (code in extract.py). landing.inspect extract.py --mode inspect the newest copy of the ERA5 selection held, no requests landing.extract extract.py --mode load read the ERA5 selection (about 12 answers) and land it when changed landing.verify extract.py --mode verify every receipt has its data file (Landing or Archive) CCKP ERA5 Landing: the World Bank Climate Change Knowledge Portal's ERA5 0.25-degree country and voivodeship series of mean air temperature (tas) and precipitation (pr), monthly and annual, as one bundle of exact API answers. Route (docs/sources/cckp_era5.md; register GL-036).

Evidence: `ingestion/to_landing/cckp_era5/__init__.py`, `ingestion/to_landing/cckp_era5/extract.py`.

## FE-31 ceidg route (PLG-014) `inferred`
- Given the declaration `ingestion/sources/ceidg.yaml`
- When its Landing activities run
- Then it behaves as described: CEIDG Landing activities (code in extract.py). landing.inspect extract.py --mode inspect the copies of the counts held, no requests landing.extract extract.py --mode load read the 102 area x status counts (API v3) and land them, once a day landing.verify extract.py --mode verify every receipt has its data file (Landing or Archive) CEIDG Landing: counts of entries in the Central Register and Information on Economic Activity (CEIDG) by voivodeship and status, read from the CEIDG and Biznes.gov.pl data warehouse API v3. Route (docs/sources/ceidg.md; register PLG-014). CEIDG offers no bulk file; the data warehouse (https://dane.biznes.gov.pl/) serves its API to registered users with a token (repository secret ''SOURCE_CEIDG_API_TOKEN'', owner, 30 Nov 2026).

Evidence: `ingestion/to_landing/ceidg/__init__.py`, `ingestion/to_landing/ceidg/extract.py`.

## FE-32 cepik route (PL-ENV-024) `inferred`
- Given the declaration `ingestion/sources/cepik.yaml`
- When its Landing activities run
- Then it behaves as described: CEPiK vehicle statistics Landing activities (register PL-ENV-024). The Ministry of Digital Affairs publishes the statistics of the Central Register of Vehicles and Drivers (CEPiK) on gov.pl: https://www.gov.pl/web/cepik/statystyki lists one page per topic and year, e.g. /web/cepik/pojazdy-zarejestrowane-w-2026-roku, with XLSX and PDF attachments (XLSX from 2016; 2015 is PDF only). Landed: the XLSX workbooks of the TOPICS below (vehicles registered by voivodeship and by vehicle type), years from FIRST_YEAR. Entity = topic and year (''<topic>_<year>''); version = the attachment's Last-Modified (download time when it is missing). The current year's workbook is replaced every month under a new attachment URL; it is downloaded on every run (unchanged bytes are not written), a closed year only when its page links an attachment URL not landed yet (a correction). Restart unit: one file.

Evidence: `ingestion/to_landing/cepik/__init__.py`.

## FE-33 cez_ari route (PLS-039) `inferred`
- Given the declaration `ingestion/sources/cez_ari.yaml`
- When its Landing activities run
- Then it behaves as described: Centrum e-Zdrowia acute respiratory infections report on dane.gov.pl: Landing activities (register PLS-039). Centrum e-Zdrowia (CeZ, dane.gov.pl institution 51) publishes dataset 3413 (licence "CC0 1.0" on the dataset record), "Raport o poradach ambulatoryjnych udzielonych z powodu ostrych infekcji układu oddechowego": outpatient medical events for acute respiratory infections (ARI) and all medical events, by ISO week, age group and powiat. Four resources share that title (Dev probe 46566716265, 1 Dec 2026): an XLSX and an HTML copy, and two CSV files, the 2023 file (weeks 2022-35 to 2023-52) and the file of 16 Sep 2024 (weeks 2022-35 to 2024-37, a superset). One entity, ''ari_powiat_weekly'': the CSV resource with the newest ''data_date''.

Evidence: `ingestion/to_landing/cez_ari/__init__.py`.

## FE-34 cez_care_reports route (PLS-040) `inferred`
- Given the declaration `ingestion/sources/cez_care_reports.yaml`
- When its Landing activities run
- Then it behaves as described: Centrum e-Zdrowia MZ-06 and MZ-11 statements on dane.gov.pl: Landing activities (register PLS-040). Centrum e-Zdrowia (CeZ, dane.gov.pl institution 51) publishes one dataset a year, "Zestawienia z realizacji opieki zdrowotnej nad uczniami w szkołach oraz z działalności ambulatoryjnej opieki zdrowotnej w <year> roku" (licence "CC0 1.0" on every dataset record): thirteen tables from the Ministry of Health statistical reports MZ-06 (health care of school pupils, by voivodeship) and MZ-11 (outpatient care, by powiat; one table by voivodeship). Datasets 2108 (2019), 3399 (2020), 3400 (2021), 4610 (2022) and 20654 (titled 2025; its files say MZ-11 2023 and school year 2023/2024) on 1 Dec 2026; the files are CSV (2019, 2022, 2025) or XLSX (2020, 2021), one per table.

Evidence: `ingestion/to_landing/cez_care_reports/__init__.py`.

## FE-35 cez_open_data route (PLS-036, PLS-037, PLS-038) `inferred`
- Given the declaration `ingestion/sources/cez_open_data.yaml`
- When its Landing activities run
- Then it behaves as described: Centrum e-Zdrowia open data on dane.gov.pl: Landing activities (registers PLS-036, PLS-037, PLS-038). Centrum e-Zdrowia (CeZ, dane.gov.pl institution 51) publishes its statistics as CSV resources of dane.gov.pl datasets (licence "CC0 1.0" on every dataset record). Nine entities, each the newest resource of one series (CSV, or ZIP for the two archives): - ''covid_powiat_daily'' (dataset 2592): persons vaccinated against COVID-19 in pharmacies by powiat and day; a new resource about monthly, each a cumulative snapshot from 1 July 2021 ("Stan na dzień ..."); - ''flu_voivodeship_daily'' (dataset 3010): persons vaccinated against influenza in pharmacies by voivodeship and day, season 2022/23 (cumulative weekly resources, the last of 4 June 2023); - ''vaccination_staff_annual'' (dataset 3021): COVID-19 and influenza vaccinations by staff type and provider type per year (one resource, 26 March …

Evidence: `ingestion/to_landing/cez_open_data/__init__.py`.

## FE-36 cez_registers route (PLS-041, PLS-042, PLS-043) `inferred`
- Given the declaration `ingestion/sources/cez_registers.yaml`
- When its Landing activities run
- Then it behaves as described: Centrum e-Zdrowia registers on dane.gov.pl: Landing activities (registers PLS-041, PLS-042, PLS-043). Centrum e-Zdrowia (CeZ, dane.gov.pl institution 51) publishes the daily exports of three registers of its Platform of Medical Registers as resources of dane.gov.pl datasets (licence "CC BY 4.0" on each dataset record). Three entities, each one resource of one format, regenerated daily under a new dated URL: - ''pharmacies'' (dataset 1925, PLS-041, Rejestr Aptek): the XLS export.

Evidence: `ingestion/to_landing/cez_registers/__init__.py`.

## FE-37 cie_sio route (PLS-022) `inferred`
- Given the declaration `ingestion/sources/cie_sio.yaml`
- When its Landing activities run
- Then it behaves as described: SIO archival education statistics on cie.gov.pl: Landing activities (register PLS-022). Centrum Informatyczne Edukacji keeps a closed archive of SIO compilations (reference dates 30 September 2010 to 2018): the index page https://cie.gov.pl/archiwalne-dane-statystyczne/ links six topic pages (''/ads-uczniowie/'', ''/ads-absolwenci/'', ''/ads-nauczyciele/'', ...), whose plain HTML links 94 workbooks (.xls and .xlsx) under ''/content/uploads/2020/09/''. Only the workbooks of the modelled families are landed (''SELECTION'', a regex on the entity): the nine graduates workbooks (2010-2018), the tidy schools-and-pupils workbook of 2018/2019 and the newest teachers workbook (persons and full-time posts, 2006-2018, which repeats the five older ones). Entity = one workbook (the file name without extension, lower case, ''[a-z0-9_]''); version = the server's Last-Modified.

Evidence: `ingestion/to_landing/cie_sio/__init__.py`.

## FE-38 companies_house route (CD-014) `inferred`
- Given the declaration `ingestion/sources/companies_house.yaml`
- When its Landing activities run
- Then it behaves as described: Companies House Landing activities: the shared bulk_file pattern, reduced before Landing, one request saved. Personal data (register CD-014: no natural persons' data; precedent O33): the monthly file has 55 columns, among them the registered office's care-of line, PO box, street lines, county and postcode and up to ten previous names. A registered office can be a director's home, a care-of line or a former name a person's. ''reduce_landing'' (''reduce: companies_house'' in the declaration) keeps the 13 columns the platform uses and drops the rest before the copy is landed, so those columns are never stored: not in Landing, the Archive or Bronze. A file without one of the kept columns, or with a row of another width, is not landed (the run fails and says why).

Evidence: `ingestion/to_landing/companies_house/__init__.py`.

## FE-39 crossref route (CD-029) `inferred`
- Given the declaration `ingestion/sources/crossref.yaml`
- When its Landing activities run
- Then it behaves as described: Crossref Landing activities: aggregate counts of the Polish-affiliated selection and the Polish funders (CD-029). No work-level records are landed: every works request has ''rows=0'' and returns only ''total-results'' and facet counts, so no titles, abstracts, author names or ORCIDs reach Landing. The selection is the works whose deposited author affiliation text matches ''Poland'' or ''Polska'' (''query.affiliation''; a field query, so an affiliation in another country that names Poland matches too, and works whose publisher deposits no affiliations are not counted).

Evidence: `ingestion/to_landing/crossref/__init__.py`.

## FE-40 dane_gov_pl route (PLG-030) `inferred`
- Given the declaration `ingestion/sources/dane_gov_pl.yaml`
- When its Landing activities run
- Then it behaves as described: dane.gov.pl catalogue (register PLG-030) Landing activities: catalogue metadata harvested by data.europa.eu. landing.inspect Landing (held copies, records of the newest) and one small request for the number of datasets the search API reports for the catalogue 'dane-gov-pl'; nothing is landed landing.extract extract.py: every dataset record of the catalogue through the search API's scroll, one request at a time with a pause, each record reduced to an allowlist of catalogue fields before it lands (docs/sources/dane_gov_pl.md); the catalogue lands only when its records changed landing.verify every receipt has its file (bulk_file pattern)

Evidence: `ingestion/to_landing/dane_gov_pl/__init__.py`.

## FE-41 eea route (GL-037) `inferred`
- Given the declaration `ingestion/sources/eea.yaml`
- When its Landing activities run
- Then it behaves as described: EEA Datahub Landing activities: the newest version of the greenhouse gas inventory (GovReg) as one CSV ZIP. The EEA publishes every version of a dataset as its own catalogue record with its own file share, so the file URL changes per release. ''resolve()'' finds it at run time, read-only and in a handful of small requests: 1. the series record's siblings (''/catalogue/srv/api/records/<series>/related?type=siblings'', JSON) whose title starts with "GovReg: National emissions reported to the UNFCCC"; the newest year in their titles; 2. for each version record of that year, its download page ''https://sdi.eea.europa.eu/data/<record>'' (the public share's token in the page) and the share's file list (public WebDAV ''PROPFIND'', depth 1); 3.

Evidence: `ingestion/to_landing/eea/__init__.py`.

## FE-42 eli_pl route (PLG-026) `inferred`
- Given the declaration `ingestion/sources/eli_pl.yaml`
- When its Landing activities run
- Then it behaves as described: ELI Poland Landing activities (register PLG-026): acts of Dziennik Ustaw (DU) and Monitor Polski (MP) by year from the Sejm's ELI API, https://api.sejm.gov.pl/eli. Entities (one JSON answer each, landed by the shared bulk_file pattern: exact bytes, parsed before landing, receipt after the file, unchanged bytes skipped; the API sends no Last-Modified, so version = download time): publishers /eli/acts: both journals with their number of acts and the years they hold (every run) acts_<DU|MP>_<y> /eli/acts/<DU|MP>/<y>: every act of the journal year in one answer (no paging), with address, ELI id, position, title, type, status, promulgation and announcement dates Which years: those the newest landed publishers answer lists for the journal (DU 1918-1939 and 1944 on, MP 1930-1939 and 1945 on).

Evidence: `ingestion/to_landing/eli_pl/__init__.py`.

## FE-43 entsog route (PL-ENV-021) `inferred`
- Given the declaration `ingestion/sources/entsog.yaml`
- When its Landing activities run
- Then it behaves as described: ENTSOG Transparency Platform Landing activities (code in extract.py). landing.inspect extract.py --mode inspect gas months of the window vs Landing (missing / open / closed), no requests landing.extract extract.py --mode load missing months newest first, then open ones; unchanged answers not kept landing.verify extract.py --mode verify every receipt has its data file (Landing or Archive)

Evidence: `ingestion/to_landing/entsog/__init__.py`.

## FE-44 epo_statistics route (EX-004) `inferred`
- Given the declaration `ingestion/sources/epo_statistics.yaml`
- When its Landing activities run
- Then it behaves as described: EPO patent statistics Landing activities (register EX-004, European Patent Office). The EPO's statistics data-download page (PAGE) links the workbooks of the current EPO Technology Dashboard edition on link.epo.org; every file name ends with ''-epo-technology-dashboard-<edition>.xlsx'' (Dev probe 45924424161, 27 Nov 2026: 36 workbooks of the 2025 edition, 18 to 173 KB, no Last-Modified or ETag). A curated selection (SELECTION) names the landed workbooks: entity = ''<code>_<edition>'', found by a regex on the file name without that ending, so each edition is its own entity and an edition stays in Landing, Bronze and Silver when the next one replaces it on the page (Gold takes the newest edition per year). A selected code that matches no link fails inspect and extract (a renamed file is never skipped silently); two editions listed at once land both.

Evidence: `ingestion/to_landing/epo_statistics/__init__.py`.

## FE-45 eurostat route (GL-001) `inferred`
- Given the declaration `ingestion/sources/eurostat.yaml`
- When its Landing activities run
- Then it behaves as described: Eurostat Landing activities (code in extract.py). landing.inspect extract.py --mode inspect provider inventory vs Landing, no downloads; writes _control/eurostat/catalogue.json (gold.coverage) landing.extract extract.py --mode load download new or changed datasets (hash-sliced jobs) landing.verify extract.py --mode verify Landing integrity and remaining gaps landing.extract with filter "structure" lands the bulk SDMX structure messages instead (structure.py; job 0 only).

Evidence: `ingestion/to_landing/eurostat/__init__.py`.

## FE-46 gddkia_gpr route (PL-ENV-022) `inferred`
- Given the declaration `ingestion/sources/gddkia_gpr.yaml`
- When its Landing activities run
- Then it behaves as described: GDDKiA Generalny Pomiar Ruchu (GPR, road traffic census) Landing activities (register PL-ENV-022). GDDKiA publishes one gov.pl page per census edition (every five years) whose attachments are the result tables as spreadsheets with PDF twins, maps, a SHP file and syntheses: https://www.gov.pl/web/gddkia/generalny-pomiar-ruchu-2025 and https://www.gov.pl/web/gddkia/generalny-pomiar-ruchu-20202021 (older editions are on archiwum.gddkia.gov.pl, not reachable from runners). Only table 2, the average annual daily traffic (SDRR) per measured section and vehicle class, is landed: national roads (dk) and voivodeship roads (dw) of both editions, plus the 2020/21 national-roads erratum (21 sections with corrected values).

Evidence: `ingestion/to_landing/gddkia_gpr/__init__.py`.

## FE-47 gddkia_mop route (PL-ENV-023) `inferred`
- Given the declaration `ingestion/sources/gddkia_mop.yaml`
- When its Landing activities run
- Then it behaves as described: GDDKiA rest areas (MOP table) Landing activities (register PL-ENV-023). GDDKiA links on https://www.gov.pl/web/gddkia/wykaz-parkingow-i-mop one workbook "Tabela MOP istniejące", the existing rest areas (miejsca obsługi podróżnych) and parkings on national roads, as an attachment (''https://www.gov.pl/attachment/<uuid>'') whose link names its edition month ("Tabela MOP - wrzesień 2026 r."). The uuid changes per edition, so the page is the entry. Entity = one edition (''mop_<yyyy>_<mm>'', from the month in the link text); version = Last-Modified; a new attachment URL lands only when its bytes differ (bulk_file.load_file). Guards, never a silent first-link pick: a page without such a link, a link whose month cannot be read, or two different links for one month stop the run. Restart unit: one file. One request at a time, PAUSE seconds apart.

Evidence: `ingestion/to_landing/gddkia_mop/__init__.py`.

## FE-48 gdelt route (CD-030) `inferred`
- Given the declaration `ingestion/sources/gdelt.yaml`
- When its Landing activities run
- Then it behaves as described: GDELT DOC 2.0 API Landing activities: daily news volume and tone per topic query (CD-030). landing.extract two bulk_file entities per gdelt_query row of warehouse/seeds/topic_signal.csv (value = the DOC API query): ''<topic>__volraw'' (mode timelinevolraw: matching articles per day and all monitored articles, ''norm'') and ''<topic>__tone'' (mode timelinetone: average tone); 3 months (the API's window) on the first landing, 2 weeks afterwards (Silver keeps the newest value per day). GDELT asks for at most one request every 5 seconds: 6 seconds between requests, and its HTTP 429 is retried with back-off by the bulk_file pattern.

Evidence: `ingestion/to_landing/gdelt/__init__.py`.

## FE-49 gdos_crfop route (PL-ENV-017) `inferred`
- Given the declaration `ingestion/sources/gdos_crfop.yaml`
- When its Landing activities run
- Then it behaves as described: GDOŚ Central Register of Nature Protection Forms (CRFOP): Landing activities (register PL-ENV-017, #3662). GDOŚ publishes CRFOP exports on dane.gov.pl, dataset 471 "Centralny Rejestr Form Ochrony Przyrody" (CC0 1.0): one workbook per form of nature protection, titled "Centralny Rejestr Form Ochrony Przyrody - <form>", uploaded as a new resource per export ("stan na" 30 Sep 2019, 13 May 2022, 9 Feb 2024, 4 Feb 2026; the files named .xls are XLSX). The GDOŚ hosts (sdi, bankdanych, crfop, geoserwis .gdos.gov.pl) refuse GitHub runners and are never requested; the dataset's links to them (CRFOP website, WMS and WFS capabilities) are listed, not landed. The resource list is read once per run from the portal's public API (''/1.4/datasets/471/resources'', no key). Entity = form (FORMS); version = the file's Last-Modified.

Evidence: `ingestion/to_landing/gdos_crfop/__init__.py`.

## FE-50 gios_air_quality route (PL-ENV-010) `inferred`
- Given the declaration `ingestion/sources/gios_air_quality.yaml`
- When its Landing activities run
- Then it behaves as described: GIOŚ air quality Landing activities: API v1 of the portal Jakość Powietrza (register PL-ENV-010). Route (docs/sources/gios_air_quality.md; Dev probes 43320759991, 43322192937, 43343164588; trial 43328632339): https://api.gios.gov.pl/pjp-api/v1/rest/ answers JSON-LD (''Accept: application/ld+json''; without it the API answers 406) and pages every list (''page'', ''size''; ''totalPages'' in the answer).

Evidence: `ingestion/to_landing/gios_air_quality/__init__.py`.

## FE-51 gios_groundwater route (PL-ENV-012) `inferred`
- Given the declaration `ingestion/sources/gios_groundwater.yaml`
- When its Landing activities run
- Then it behaves as described: GIOŚ groundwater monitoring results: Landing activities (register PL-ENV-012, #2870). GIOŚ publishes the yearly results of the groundwater quality monitoring of the State Environmental Monitoring (PMŚ) on dane.gov.pl, dataset 1405 "Państwowy Monitoring Środowiska - monitoring jakości wód podziemnych" (CC BY 4.0, update frequency "Rocznie"): one file per year and indicator group, titled "Wyniki badań w <year>r. wskaźników fizykochemicznych NIEORGANICZNYCH|ORGANICZNYCH - monitoring jakości wód podziemnych - monitoring diagnostyczny| operacyjny" (2019 and 2020 as CSV, 2021 on as XLSX; 12 files 2019-2024 on 26 Nov 2026, Dev probe 45810873298). The producer's own portal https://mjwp.gios.gov.pl/ answered every request, robots.txt included, with HTTP 403 and a maintenance page on 26 Nov 2026 (Dev probes 45809388367, 45809752001); it is not used (docs/sources/gios_groundwater.md).

Evidence: `ingestion/to_landing/gios_groundwater/__init__.py`.

## FE-52 gios_surface_water route (PL-ENV-011) `inferred`
- Given the declaration `ingestion/sources/gios_surface_water.yaml`
- When its Landing activities run
- Then it behaves as described: GIOŚ surface-water status assessment 2019-2024: Landing activities (register PL-ENV-011, #3312). GIOŚ publishes the status classification of the surface water bodies (JCWP) of the State Environmental Monitoring (PMŚ), assessment 2019-2024, as five public ArcGIS MapServer services of its water portal (https://wody.gios.gov.pl/arcgis/rest/services/PJWP, ''Ocena_stanu_JCWP_<category>_2019_2024''): rivers, dam reservoirs, lakes, transitional and coastal waters, one layer per assessment (ecological status, ecological potential, chemical status, overall status, and for rivers and lakes the overall status with statistical methods; LAYERS, Dev probe 45922872272).

Evidence: `ingestion/to_landing/gios_surface_water/__init__.py`.

## FE-53 gis_sanitary route (PLS-018) `inferred`
- Given the declaration `ingestion/sources/gis_sanitary.yaml`
- When its Landing activities run
- Then it behaves as described: GIS sanitary report: Landing activities (register PLS-018). Every annual report on https://www.gov.pl/web/gis/raport---stan-sanitarny-kraju is one bulk_file entity of the seed list in ingestion/sources/gis_sanitary.yaml (''ssk_<year>'' / ''pis_<year>'': the PDF attachment address read on that page). Landing, receipts and versions are the shared bulk_file pattern's. landing.inspect seed list vs Landing (bulk_file inspect), plus the page check below; no writes landing.extract the files that are missing or whose Last-Modified (read case-insensitively from the headers of a streamed GET whose body is not read) is newer than the newest landed version, 5 s apart: the reports are 4 to 38 MB and almost never replaced; the bulk_file load then skips unchanged bytes; plus the page check.

Evidence: `ingestion/to_landing/gis_sanitary/__init__.py`.

## FE-54 gpw_ebi route (CD-007) `inferred`
- Given the declaration `ingestion/sources/gpw_ebi.yaml`
- When its Landing activities run
- Then it behaves as described: GPW EBI (CD-007) Landing activities: the EBI rows of GPW's public report list, https://www.gpw.pl/espi-ebi-reports. landing.inspect the newest EBI rows against Landing (one request); no writes landing.extract the list with only "EBI" ticked, newest first, through the page's own "Show more" request (the form posted to ajaxindex.php on the same host, 15 rows a request), from the top down to the newest landed day or 8 days back, whichever is older; back to 1 January of the previous year on the first run. One request at a time, 5 seconds apart, the platform's User-Agent; list rows only, never a report page or attachment, and never https://www.gpw.pl/ebi, which refuses automated clients (decision D40). ESPI rows are not asked for (they are CD-006, knf_espi) and are dropped if one is answered.

Evidence: `ingestion/to_landing/gpw_ebi/__init__.py`.

## FE-55 gtfs_gdansk route (PL-ENV-029) `inferred`
- Given the declaration `ingestion/sources/gtfs_gdansk.yaml`
- When its Landing activities run
- Then it behaves as described: ZTM Gdańsk GTFS (register PL-ENV-029): Landing activities, ingestion/common/gtfs.py. landing.inspect feed URLs (HEAD) vs the windows landed; no writes landing.extract download each feed once; land it under <feed>_<first>_<last> unless those bytes are held landing.verify every receipt of every window has its file (Landing or Archive)

Evidence: `ingestion/to_landing/gtfs_gdansk/__init__.py`.

## FE-56 gtfs_krakow route (PL-ENV-031) `inferred`
- Given the declaration `ingestion/sources/gtfs_krakow.yaml`
- When its Landing activities run
- Then it behaves as described: ZTP Kraków GTFS (register PL-ENV-031): Landing activities, ingestion/common/gtfs.py. landing.inspect feed URLs (HEAD) vs the windows landed; no writes landing.extract download each feed once; land it under <feed>_<first>_<last> unless those bytes are held landing.verify every receipt of every window has its file (Landing or Archive)

Evidence: `ingestion/to_landing/gtfs_krakow/__init__.py`.

## FE-57 gtfs_poznan route (PL-ENV-030) `inferred`
- Given the declaration `ingestion/sources/gtfs_poznan.yaml`
- When its Landing activities run
- Then it behaves as described: ZTM Poznań GTFS (register PL-ENV-030): Landing activities, ingestion/common/gtfs.py. landing.inspect feed URLs (HEAD) vs the windows landed; no writes landing.extract download each feed once; land it under <feed>_<first>_<last> unless those bytes are held landing.verify every receipt of every window has its file (Landing or Archive)

Evidence: `ingestion/to_landing/gtfs_poznan/__init__.py`.

## FE-58 gtfs_wroclaw route (PL-ENV-032) `inferred`
- Given the declaration `ingestion/sources/gtfs_wroclaw.yaml`
- When its Landing activities run
- Then it behaves as described: Wrocław public transport GTFS (register PL-ENV-032): Landing activities, ingestion/common/gtfs.py. landing.inspect feed URLs (HEAD) vs the windows landed; no writes landing.extract download each feed once; land it under <feed>_<first>_<last> unless those bytes are held landing.verify every receipt of every window has its file (Landing or Archive)

Evidence: `ingestion/to_landing/gtfs_wroclaw/__init__.py`.

## FE-59 gugik_egib route (PL-ENV-006) `inferred`
- Given the declaration `ingestion/sources/gugik_egib.yaml`
- When its Landing activities run
- Then it behaves as described: GUGiK KI EGiB aggregate WFS Landing: parcel and building counts per powiat (resultType=hits). No feature is read. https://mapy.geoportal.gov.pl/wss/service/PZGIK/EGIB/WFS/UslugaZbiorcza (WFS 2.0.0) gathers the county EGiB WFS services every day. Its feature types have no county attribute, so a powiat's count is a ''resultType=hits'' request with a ''fes:PropertyIsLike'' filter ''<powiat TERYT>%'' on the identifier, which starts with the cadastral unit code: ''ID_DZIALKI'' (ms:dzialki, e.g. "146502_8.0615.1") and ''ID_BUDYNKU'' (ms:budynki). ''NUMER_JEDNOSTKI'' is not used: it is empty for Warsaw (0 against 287,930 by ID_DZIALKI, Dev probes in docs/sources/gugik_egib.md). A snapshot ("round") of a feature type = the unfiltered national count (part ''PL'') and, per voivodeship, its ''<WW>%'' count and its POWIATS (part ''<WW>''): 397 requests, one at a time, PAUSE apart.

Evidence: `ingestion/to_landing/gugik_egib/__init__.py`.

## FE-60 gugik_nmt route (PL-ENV-005) `inferred`
- Given the declaration `ingestion/sources/gugik_nmt.yaml`
- When its Landing activities run
- Then it behaves as described: GUGiK elevation sheet indexes (WFS "Skorowidze" of NMT, NMPT and the LIDAR measurement data) Landing activities. No raster, grid or point cloud is ever requested. Six WFS 2.0.0 services under https://mapy.geoportal.gov.pl/wss/service/PZGIK/ (GML 3.2, paging), one per product and vertical datum (SERVICES): NumerycznyModelTerenu (NMT, terrain model), NumerycznyModelPokryciaTerenu (NMPT, surface model) and DanePomiaroweLidar (LIDAR point clouds), each EVRF2007 and KRON86.

Evidence: `ingestion/to_landing/gugik_nmt/__init__.py`.

## FE-61 gugik_orto route (PL-ENV-004) `inferred`
- Given the declaration `ingestion/sources/gugik_orto.yaml`
- When its Landing activities run
- Then it behaves as described: GUGiK orthophoto sheet index (WFS "Skorowidze") Landing activities. No imagery is ever requested. https://mapy.geoportal.gov.pl/wss/service/PZGIK/ORTO/WFS/Skorowidze (WFS 2.0.0, GML 3.2 only, paging) publishes one feature type per year of the data, ''gugik:SkorowidzOrtofomapy<YYYY>'': one feature per orthophoto sheet edition with its sheet id (godło), year, date, pixel size, colour, source, CRS, submission number, download link, PZGiK date, file size and the sheet footprint (polygon, EPSG:2180). Entity = one year's feature type (''orto_<YYYY>''); version = the download time (the service gives no version).

Evidence: `ingestion/to_landing/gugik_orto/__init__.py`.

## FE-62 gus_bdl route (PLS-001) `inferred`
- Given the declaration `ingestion/sources/gus_bdl.yaml`
- When its Landing activities run
- Then it behaves as described: GUS BDL → Landing (docs/landing.md). Entity = subgroup (P####), version = its lastUpdate. landing.inspect inspect.py: subgroups' lastUpdate (BDL API) vs Landing → current / stale / missing landing.verify verify.py: every receipt has its file, in Landing or the Archive landing.extract metadata.py: variables of every subgroup with data, as API pages (resumable); the filter selects subgroups (globs); "units" in the filter also lands the unit list.

Evidence: `ingestion/to_landing/gus_bdl/__init__.py`.

## FE-63 gus_culture route (PLS-027) `inferred`
- Given the declaration `ingestion/sources/gus_culture.yaml`
- When its Landing activities run
- Then it behaves as described: GUS Kultura i dziedzictwo narodowe: Landing activities (register PLS-027). Shared logic in ingestion/common/gus_publications.py: the series page links the newest edition, each edition page links the other editions and its tables file; entity = one edition (''kultura_<year>''), from 2019. landing.inspect editions the pages list vs Landing; no writes landing.extract editions not landed yet, plus the newest edition again (unchanged bytes skipped) landing.verify every receipt has its file (bulk_file pattern)

Evidence: `ingestion/to_landing/gus_culture/__init__.py`.

## FE-64 gus_culture_participation route (PLS-028) `inferred`
- Given the declaration `ingestion/sources/gus_culture_participation.yaml`
- When its Landing activities run
- Then it behaves as described: GUS Uczestnictwo ludności w kulturze: Landing activities (register PLS-028). Shared logic in ingestion/common/gus_publications.py: the series page links the newest edition, each edition page links the other editions and its tables file; entity = one edition (''uczestnictwo_<year>''), from 2019. landing.inspect editions the pages list vs Landing; no writes landing.extract editions not landed yet, plus the newest edition again (unchanged bytes skipped) landing.verify every receipt has its file (bulk_file pattern)

Evidence: `ingestion/to_landing/gus_culture_participation/__init__.py`.

## FE-65 gus_dbw route (PLS-002) `inferred`
- Given the declaration `ingestion/sources/gus_dbw.yaml`
- When its Landing activities run
- Then it behaves as described: GUS DBW Landing activities (code in extract.py). landing.inspect extract.py --mode inspect website inventory of bulk ZIP files vs Landing, no downloads landing.extract extract.py --mode load missing and changed files (unchanged bytes skipped) landing.verify extract.py --mode verify every receipt has its data file (Landing or Archive) GUS DBW (Dziedzinowe Bazy Wiedzy) Landing: the website's bulk ZIP files.

Evidence: `ingestion/to_landing/gus_dbw/__init__.py`, `ingestion/to_landing/gus_dbw/extract.py`.

## FE-66 gus_health route (PLS-004) `inferred`
- Given the declaration `ingestion/sources/gus_health.yaml`
- When its Landing activities run
- Then it behaves as described: GUS Zdrowie i ochrona zdrowia: Landing activities (register PLS-004, health family; #2452). Shared logic in ingestion/common/gus_publications.py: the health subject page links the newest edition, each edition page links the other editions and its tables file; entity = one edition (''zdrowie_<year>''), from 2012. The tables link is named "... tablice" (2013-2016), "Tablice w formacie XLSX" or "Aneks tabelaryczny w formacie XLSX" (2017-), and in 2012 only by the edition title (the ZIP beside the PDF of the same name); the ZIP of the 2010 edition linked from every page ("... w 2010 roku 4.31 MB", no XLSX inside) matches none of these. landing.inspect editions the pages list vs Landing; no writes landing.extract editions not landed yet, plus the newest edition again (unchanged bytes skipped) landing.verify every receipt has its file (bulk_file pattern)

Evidence: `ingestion/to_landing/gus_health/__init__.py`.

## FE-67 gus_strateg route (PLS-003) `inferred`
- Given the declaration `ingestion/sources/gus_strateg.yaml`
- When its Landing activities run
- Then it behaves as described: GUS STRATEG Landing activities (code in extract.py). landing.inspect extract.py --mode inspect the newest copy of the SOR selection held, no requests landing.extract extract.py --mode load read the SOR selection (about 190 answers) and land it when changed landing.verify extract.py --mode verify every receipt has its data file (Landing or Archive) GUS STRATEG Landing: the indicators of the Strategy for Responsible Development (SOR) with their observed values for the EU and its countries and for the voivodeships, as one bundle of exact API answers. Route (docs/sources/gus_strateg.md; register PLS-003).

Evidence: `ingestion/to_landing/gus_strateg/__init__.py`, `ingestion/to_landing/gus_strateg/extract.py`.

## FE-68 gus_teryt route (PLS-007) `inferred`
- Given the declaration `ingestion/sources/gus_teryt.yaml`
- When its Landing activities run
- Then it behaves as described: GUS TERYT Landing activities (code in extract.py). landing.inspect extract.py --mode inspect Landing versions per catalogue, no requests landing.extract extract.py --mode load download the 8 full files; write newer versions only landing.verify extract.py --mode verify every receipt has its data file (Landing or Archive) GUS TERYT Landing: full files TERC, SIMC, ULIC and WMRODZ from the public eTERYT page. Route (docs/sources/gus_teryt.md): the public "pliki pełne" page of eTERYT serves each catalogue as a ZIP (XML + CSV) through an ASP.NET form postback; no account and no browser are needed (the SOAP service TERYT ws1 needs an account). One page load and one request per file, one at a time with a pause. Entity = catalogue variant: TERC_Urzedowy, TERC_Adresowy, SIMC_Urzedowy, SIMC_Adresowy, SIMC_Statystyczny, ULIC_Urzedowy, ULIC_Adresowy, WMRODZ.

Evidence: `ingestion/to_landing/gus_teryt/__init__.py`, `ingestion/to_landing/gus_teryt/extract.py`.

## FE-69 gus_tourism route (PLS-035) `inferred`
- Given the declaration `ingestion/sources/gus_tourism.yaml`
- When its Landing activities run
- Then it behaves as described: GUS Turystyka: Landing activities (register PLS-035). Shared logic in ingestion/common/gus_publications.py: the series page links the newest edition, each edition page links the other editions and its tables file; entity = one edition (''turystyka_<year>''), from 2019. landing.inspect editions the pages list vs Landing; no writes landing.extract editions not landed yet, plus the newest edition again (unchanged bytes skipped) landing.verify every receipt has its file (bulk_file pattern)

Evidence: `ingestion/to_landing/gus_tourism/__init__.py`.

## FE-70 imgw_api route (PL-ENV-008) `inferred`
- Given the declaration `ingestion/sources/imgw_api.yaml`
- When its Landing activities run
- Then it behaves as described: IMGW public data API Landing: snapshots of the current-state endpoints through the shared bulk_file pattern. The two files declared in ingestion/sources/imgw_api.yaml are landed as JSON (exact bytes, receipt after the file, version = download time; a response with the same SHA-256 as the newest copy is skipped). ''landing.extract'' is the pattern's load with one rule added: a file marked ''daily: true'' (the meteo endpoint, used for the station dimension, about 520 KB) is fetched only when its newest copy is more than 20 hours old, so the frequent synop snapshots do not bring a station list each time. The age comes from the receipt key names of one listing. landing.inspect and landing.verify are the pattern's.

Evidence: `ingestion/to_landing/imgw_api/__init__.py`.

## FE-71 imgw_archive route (PL-ENV-009) `inferred`
- Given the declaration `ingestion/sources/imgw_archive.yaml`
- When its Landing activities run
- Then it behaves as described: IMGW public observation archive Landing activities: daily synoptic station files (dobowe/synop). https://danepubliczne.imgw.pl/data/dane_pomiarowo_obserwacyjne/dane_meteorologiczne/dobowe/synop/ is an Apache directory index: five-year folders 1966_1970 … 1996_2000 (one ZIP per station and five years), year folders 2001 … <last year> (one ZIP per station and year) and the current year (one ZIP per month, all stations). Each ZIP holds the daily synop file s_d_* (and, until mid-2024, s_d_t_*). ''catalogue()'' lists the folders (one request per folder, about 35 in total) and gives one entity per ZIP: ''synop_daily_<file name without _s.zip>'', e.g. ''synop_daily_2025_690'' (station 690, 2025), ''synop_daily_1991_1995_695'', ''synop_daily_2026_10'' (October 2026, all stations).

Evidence: `ingestion/to_landing/imgw_archive/__init__.py`.

## FE-72 internet_gov_broadband route (PL-ENV-034) `inferred`
- Given the declaration `ingestion/sources/internet_gov_broadband.yaml`
- When its Landing activities run
- Then it behaves as described: internet.gov.pl broadband report: Landing activities (register PL-ENV-034). The national PDF of every edition is one bulk_file entity of the seed list in ingestion/sources/internet_gov_broadband.yaml (one row per reference quarter: the attachment address read on the edition's gov.pl release page). Landing, receipts and versions are the shared bulk_file pattern's. landing.inspect seed list vs Landing (bulk_file inspect), plus the edition check below; no writes landing.extract every seed file, 3 s apart; unchanged bytes are skipped (bulk_file load), plus the edition check landing.verify every receipt has its file (bulk_file verify) Edition check: the release pages have no stable index, so a new edition only enters through a new seed row.

Evidence: `ingestion/to_landing/internet_gov_broadband/__init__.py`.

## FE-73 irena_stat route (GL-035) `inferred`
- Given the declaration `ingestion/sources/irena_stat.yaml`
- When its Landing activities run
- Then it behaves as described: IRENASTAT Landing activities (code in extract.py). landing.inspect extract.py --mode inspect IRENASTAT tables listed vs Landing (one listing request) landing.extract extract.py --mode load read a new table release in parts and land it as one ZIP landing.verify extract.py --mode verify every receipt has its data file (Landing or Archive) IRENASTAT Landing: IRENA's electricity statistics by country, technology, data type (installed capacity in MW, generation in GWh), grid connection and year, from the IRENASTAT PxWeb API, as one bundle of exact API answers. Route (docs/sources/irena_stat.md; register GL-035). IRENASTAT publishes no bulk file; its PxWeb API v1 ''https://pxweb.irena.org/api/v1/en/IRENASTAT'' lists folders and tables (GET) and answers data to POST queries (JSON-stat 2.0).

Evidence: `ingestion/to_landing/irena_stat/__init__.py`, `ingestion/to_landing/irena_stat/extract.py`.

## FE-74 kgpsp_interventions route (EX-003) `inferred`
- Given the declaration `ingestion/sources/kgpsp_interventions.yaml`
- When its Landing activities run
- Then it behaves as described: KG PSP fire-service intervention statistics: Landing activities (register EX-003). The Headquarters of the State Fire Service publishes on https://www.gov.pl/web/kgpsp/interwencje-psp, per year since 2016, two ZIP attachments (''https://www.gov.pl/attachment/<uuid>''): the standard summary tables ("tabele stałych zestawień") and the data from incident reports ("zestawienie danych z informacji ze zdarzeń"). Only the standard tables are landed; the incident-report archives are left out (docs/sources/kgpsp_interventions.md). The attachment uuids change when a file is replaced, so the page is the entry.

Evidence: `ingestion/to_landing/kgpsp_interventions/__init__.py`.

## FE-75 knf_espi route (CD-006) `inferred`
- Given the declaration `ingestion/sources/knf_espi.yaml`
- When its Landing activities run
- Then it behaves as described: KNF ESPI (CD-006) Landing activities: the public OAM list of issuer reports, https://moam.knf.gov.pl/moam.nsf. landing.inspect today's list against Landing (today's pages are the only requests); no writes landing.extract the list's view by day of receipt (''mOAM?readForm&RestrictToCategory=<day>'', its own pager, 20 reports a page): today and the 8 days before on every (weekly, O46) run, every older day without a copy (a day a past run failed on, weekends included), and on the first runs every day back to 1 January of the previous year, newest first, within the time budget. One request at a time, 5 seconds apart, the platform's User-Agent; list pages only, never a report page or file (decision D40).

Evidence: `ingestion/to_landing/knf_espi/__init__.py`.

## FE-76 knf_pensions route (PLG-018) `inferred`
- Given the declaration `ingestion/sources/knf_pensions.yaml`
- When its Landing activities run
- Then it behaves as described: KNF pension statistics Landing activities (register PLG-018): the quarterly PPK information. KNF publishes every statistics release as its own article of the listing https://www.knf.gov.pl/publikacje_i_opracowania/dane_statystyczne (filtered by market with ''?categories=/publikacje_i_opracowania/dane_statystyczne/PPK''), so the file URL and the article change with every release. The quarterly PPK release ("Wartość aktywów netto funduszy zdefiniowanej daty (PPK) wg stanu na koniec <quarter> kwartału <year>") links one XLSX that holds the whole series since the first quarter of 2020 (rolling), so only the newest release is landed. Entity = ''ppk_quarterly''; version = the file's Last-Modified (download time when absent: KNF sends none), written only when the SHA-256 changed. robots.txt of www.knf.gov.pl allows every agent (Dev probe 45758367857). Restart unit: the file.

Evidence: `ingestion/to_landing/knf_pensions/__init__.py`.

## FE-77 knf_warnings route (PLG-019) `inferred`
- Given the declaration `ingestion/sources/knf_warnings.yaml`
- When its Landing activities run
- Then it behaves as described: KNF public warning list (PLG-019) Landing activities (code in extract.py). landing.inspect extract.py --mode inspect one GET of the list page, parsed and checked, no writes landing.extract extract.py --mode load the list, reduced to the kept fields, written when its SHA-256 changed landing.verify extract.py --mode verify every receipt has its data file (Landing or Archive) KNF public warning list Landing: one page, reduced before Landing to the fields the register allows. Route (docs/sources/knf_warnings.md, register PLG-019): https://www.knf.gov.pl/dla_konsumenta/ostrzezenia_publiczne holds the whole list (about 800 KB of HTML, 668 entries on 27 Nov 2026) in one table per legal-basis section, each headed "Zawiadomienia o podejrzeniu popełnienia przestępstwa z art. ..."; robots.txt allows every agent.

Evidence: `ingestion/to_landing/knf_warnings/__init__.py`, `ingestion/to_landing/knf_warnings/extract.py`.

## FE-78 kowr_markets route (PLS-033) `inferred`
- Given the declaration `ingestion/sources/kowr_markets.yaml`
- When its Landing activities run
- Then it behaves as described: KOWR weekly grain market reports: Landing activities (register PLS-033). KOWR publishes its weekly "Raport o sytuacji na rynku zbóż w okresie <Monday> – <Sunday>" only as a PDF attachment of two gov.pl pages: https://www.gov.pl/web/kowr/raporty-tygodniowe (the latest four weeks of grain, meat, dairy and the combined report) and the archive https://www.gov.pl/web/kowr/Rynek-zboz (175 grain reports, March 2023 to about five weeks back; Dev probe 45895465874). Entity = one report week (''grain_<yyyymmdd>'', the Monday the link text names); version = the server's Last-Modified. A week not yet landed is downloaded once; the weeks of raporty-tygodniowe are read again on every run, so a replaced file lands as a new version (unchanged bytes are skipped). Restart unit: one file. One request at a time, PAUSE seconds apart (gov.pl attachments), time-budgeted; the rest waits for the next run.

Evidence: `ingestion/to_landing/kowr_markets/__init__.py`.

## FE-79 lasy_bdl route (PL-ENV-018) `inferred`
- Given the declaration `ingestion/sources/lasy_bdl.yaml`
- When its Landing activities run
- Then it behaves as described: Lasy Państwowe BDL WFS: Landing reduction (register PL-ENV-018, #3301). Landing, receipts and versions are the shared bulk_file pattern's (ingestion/sources/lasy_bdl.yaml), with ''reduce: lasy_bdl'' (''reduce_landing'' below). GeoServer's GeoJSON answer ends with the member ''"timeStamp":"<time of the request>"'', so two reads of an unchanged layer differ (Dev trial 45898596886: the second read of each layer had the same size and another SHA-256) and a copy would land on every run. What lands is the answer byte for byte without that one member; every feature, attribute, coordinate and the other top-level members (totalFeatures, numberMatched, numberReturned, crs) stay as sent. An answer without exactly one such member near its end fails the download (a changed answer format is not guessed). No activities of its own: landing.inspect, extract and verify are the bulk_file pattern's.

Evidence: `ingestion/to_landing/lasy_bdl/__init__.py`.

## FE-80 mf_jst_budgets route (PLG-010) `inferred`
- Given the declaration `ingestion/sources/mf_jst_budgets.yaml`
- When its Landing activities run
- Then it behaves as described: Ministry of Finance local-government budget reports Landing activities (register PLG-010). The Ministry of Finance publishes the budget reports of local-government units (sprawozdania budżetowe JST) on gov.pl: per year a page ("2025 r.", linked from https://www.gov.pl/web/finanse/sprawozdania-budzetowe) with a sub-page "Zestawienia zbiorcze" of summary workbooks, one XLSX per quarter, unit type and report family: ''<Type>_<DW|ZN>_<year>_k<quarter>_<YYYYMMDD>.xlsx'' (Type: Gminy, Miasta (cities with powiat rights), Powiaty, Wojew (voivodeships), JST (all units), Związki (unions); DW: revenue and expenditure, ZN: liabilities and receivables; the date is the file's preparation date).

Evidence: `ingestion/to_landing/mf_jst_budgets/__init__.py`.

## FE-81 mrirw_zsrir route (PLS-032) `inferred`
- Given the declaration `ingestion/sources/mrirw_zsrir.yaml`
- When its Landing activities run
- Then it behaves as described: MRiRW ZSRIR market bulletins: Landing activities (register PLS-032, zsrir.minrol.gov.pl). The ministry's ZSRIR portal publishes each market's weekly bulletin ("Biuletyn informacyjny - rynek ...") as an XLSX and a PDF file; the portal's own public endpoints list them (''/api/ZsrirData/GetReportFileList?id=<report>'': id, period, publication time and file name of every file since August 2024) and serve them (''/api/ZsrirData/DownloadReportFile?id=<file>''). No sign-in. Entity = one market's bulletin (MARKETS), version = download time (the server sends no Last-Modified); only the newest XLSX issue is landed, because its monthly sheets carry the whole history Silver reads (milk 2004-, cereals about 20 years, pigs the last five years). A copy lands only when the newest file id changed and its SHA-256 differs from the landed copy.

Evidence: `ingestion/to_landing/mrirw_zsrir/__init__.py`.

## FE-82 mrpips_social_assistance route (PLS-031) `inferred`
- Given the declaration `ingestion/sources/mrpips_social_assistance.yaml`
- When its Landing activities run
- Then it behaves as described: MRPiPS social assistance statistics Landing activities (register PLS-031). The Ministry of Family, Labour and Social Policy publishes, per year, a page "Statystyka za rok <year>" (linked from https://www.gov.pl/web/rodzina/statystyki-pomocy-spolecznej, years 1999 onwards) with the annual reports as old Excel (.xls) attachments: MRPiPS-03 (social assistance benefits, beneficiaries and reasons, by voivodeship), MRPiPS-05 and MRPiPS-06. Only MRPiPS-03 is landed (the form was named MPiPS-03 and MRiPS-03 in some years); a "korekta" (corrected) attachment replaces the original. Entity = one year (''mrpips03_<year>''); version = download time (gov.pl sends no Last-Modified); an attachment URL already landed is not downloaded again, a new URL (a correction) lands as a new version. Restart unit: one file.

Evidence: `ingestion/to_landing/mrpips_social_assistance/__init__.py`.

## FE-83 mrpips_unemployment route (PLS-029) `inferred`
- Given the declaration `ingestion/sources/mrpips_unemployment.yaml`
- When its Landing activities run
- Then it behaves as described: MRPiPS registered unemployment Landing activities (register PLS-029). The Ministry of Family, Labour and Social Policy publishes, each month on the Public Employment Services portal (psz.praca.gov.pl, "Bezrobocie rejestrowane"), a ZIP "statystyki strukturalne <month> <year>" with the month's tables: ''Stopa bezrobocia rejestrowanego MM_YYYY.xlsx'' (registered unemployed in thousands and the registered unemployment rate for Poland, the 16 voivodeships and every powiat, with TERYT codes), ''MRPiPS-01_Tablice_wynikowe_MM_YYYY.xlsx'' (the MRPiPS-01 report's result tables), ''Dane_MM_YYYY.xlsx'' and a PDF report. Entity = one month (''stat_YYYY_MM''), version = the file's Last-Modified (written only when the SHA-256 changed, so a corrected ZIP lands as a new version).

Evidence: `ingestion/to_landing/mrpips_unemployment/__init__.py`.

## FE-84 ms_isws route (PLG-031) `inferred`
- Given the declaration `ingestion/sources/ms_isws.yaml`
- When its Landing activities run
- Then it behaves as described: ISWS justice statistics Landing activities (register PLG-031, Ministry of Justice). The Ministry of Justice's statistical information service (Informator Statystyczny Wymiaru Sprawiedliwości) lists its multi-year workbooks ("Opracowania wieloletnie") on one page, HUB: every workbook is a link ''download,2853,<n>.html'' whose text is the workbook's title; ''<n>'' is the position in the list, so the URL is not an identifier. A curated selection (SELECTION) names each landed workbook: entity = a short code of ours, found by a regex on the link text (the title), which must match exactly one link, so a renamed or removed title fails Landing instead of being skipped.

Evidence: `ingestion/to_landing/ms_isws/__init__.py`.

## FE-85 ms_krs route (PLG-012) `inferred`
- Given the declaration `ingestion/sources/ms_krs.yaml`
- When its Landing activities run
- Then it behaves as described: Open KRS API (Ministry of Justice) Landing activities: current extracts of the KRS numbers GLEIF lists. landing.inspect Landing per part (held copies, records) and one request for yesterday's bulletin of changed KRS numbers, to see that the API answers; no extract is requested landing.extract extract.py: first the held numbers that the daily bulletins list since their last request, then selected numbers not held yet, one request at a time with a pause, within the time budget; each answer is reduced to the entity-level allowlist before it lands (docs/sources/ms_krs.md); filter ''upto=<KRS number>'' limits the selection landing.verify every receipt has its file (bulk_file pattern)

Evidence: `ingestion/to_landing/ms_krs/__init__.py`.

## FE-86 mz_health_bulletin route (PLS-017) `inferred`
- Given the declaration `ingestion/sources/mz_health_bulletin.yaml`
- When its Landing activities run
- Then it behaves as described: MZ / Centrum e-Zdrowia statistical bulletin: Landing activities (register PLS-017, #2957). The bulletin page https://ezdrowie.gov.pl/portal/home/badania-i-dane/biuletyn-statystyczny lists every edition as a plain HTML attachment link (no script, no API): "Biuletyn Statystyczny <year>" (PDF, 2000-2025; 2000, 2004 and 2005 as RAR) and, from the 2019 edition, "Biuletyn Statystyczny <year> tablice" (XLSX), under /downloadFile/<id> (2022 on) or /pobierz/biuletyn-statystyczny-<year>-tablice (2019-2021). Only the XLSX tables are landed (PDF table extraction is a separate Task); entity = one edition (''tablice_<year>'', the edition year, not the reference year); version = download time (the server sends no Last-Modified), written only when the SHA-256 changed. A link not landed yet is downloaded; the newest edition is downloaded again on every run (a correction can keep its link).

Evidence: `ingestion/to_landing/mz_health_bulletin/__init__.py`.

## FE-87 nbp route (PLG-001) `inferred`
- Given the declaration `ingestion/sources/nbp.yaml`
- When its Landing activities run
- Then it behaves as described: NBP Landing activities (code in extract.py). landing.inspect extract.py --mode inspect expected table-quarters vs Landing, no downloads landing.extract extract.py --mode load missing quarters, then open quarters (unchanged bytes skipped) landing.verify extract.py --mode verify every receipt has its data file (Landing or Archive) NBP Landing: exchange-rate tables A, B, C and gold prices from the NBP Web API. Route (docs/sources/nbp.md): the Web API (https://api.nbp.pl) is the documented machine interface; one request may cover at most 93 days, so the entity is one table and one calendar quarter (''A_2024Q1'', ''GOLD_2024Q1''). The yearly CSV/XLS archives on nbp.pl are human exports and add only pre-2002 history (backlog).

Evidence: `ingestion/to_landing/nbp/__init__.py`, `ingestion/to_landing/nbp/extract.py`.

## FE-88 nfz_contracts route (PLS-014) `inferred`
- Given the declaration `ingestion/sources/nfz_contracts.yaml`
- When its Landing activities run
- Then it behaves as described: NFZ contracts Landing activities (code in extract.py). landing.inspect extract.py --mode inspect years and branches in scope vs Landing, no downloads but the year range landing.extract extract.py --mode load missing years and branches, then the open and stale ones landing.verify extract.py --mode verify every receipt has its data file (Landing or Archive) NFZ contracts API Landing: the agreements NFZ branches signed, per contract year and branch. Route (docs/sources/nfz_contracts.md; register PLS-014). NFZ publishes no bulk file of its contract register; the API ''https://api.nfz.gov.pl/app-umw-api/'' (version 1.2) lists agreements only for one year and one branch at a time (''/agreements?year=<y>&branch=<nn>'', both required), at most 25 a page. Entity = one year and branch, ''agreements_<year>_<branch>'': every page of that list.

Evidence: `ingestion/to_landing/nfz_contracts/__init__.py`, `ingestion/to_landing/nfz_contracts/extract.py`.

## FE-89 nfz_pharmacy_refunds route (PLS-013) `inferred`
- Given the declaration `ingestion/sources/nfz_pharmacy_refunds.yaml`
- When its Landing activities run
- Then it behaves as described: NFZ pharmacy refunds Landing activities (code in extract.py). landing.inspect extract.py --mode inspect 255 area x ATC entities vs Landing (one request: /available-periods) landing.extract extract.py --mode load missing entities, then entities older than the source's end-date landing.verify extract.py --mode verify every receipt has its data file (Landing or Archive) NFZ pharmacy refunds Landing: monthly reimbursement totals of the NFZ statistics API (register PLS-013). Route (docs/sources/nfz_pharmacy_refunds.md): NFZ publishes no bulk file; the API ''app-stat-api-ra'' (v1.0) is the source.

Evidence: `ingestion/to_landing/nfz_pharmacy_refunds/__init__.py`, `ingestion/to_landing/nfz_pharmacy_refunds/extract.py`.

## FE-90 nfz_services route (PLS-012) `inferred`
- Given the declaration `ingestion/sources/nfz_services.yaml`
- When its Landing activities run
- Then it behaves as described: NFZ statistics API, services (JGP) Landing activities (code in extract.py). landing.inspect extract.py --mode inspect dictionaries vs Landing, the canary benefits' index; no writes landing.extract extract.py --mode load dictionaries, missing benefits, then the benefits checked in this run landing.verify extract.py --mode verify every receipt has its data file (Landing or Archive)

Evidence: `ingestion/to_landing/nfz_services/__init__.py`.

## FE-91 nfz_waiting_times route (PLS-015) `inferred`
- Given the declaration `ingestion/sources/nfz_waiting_times.yaml`
- When its Landing activities run
- Then it behaves as described: NFZ waiting times Landing activities (code in extract.py). landing.inspect extract.py --mode inspect this month's 32 entities (case x voivodeship) vs Landing, no requests landing.extract extract.py --mode load this month's missing entities, every page of each landing.verify extract.py --mode verify every receipt has its data file (Landing or Archive) NFZ waiting times (API Terminy Leczenia v1.4) Landing: a monthly snapshot of every queue, by case and voivodeship. Route (docs/sources/nfz_waiting_times.md; register PLS-015). NFZ publishes no bulk file of the waiting-times register; the API ''https://apinfz.nfz.gov.pl/app-itl-api-pcus/queues'' (version 1.4, live since 10 July 2026) answers the queues of one case (1 stable, 2 urgent) and one voivodeship (NFZ codes 01-16) at most 25 records a page.

Evidence: `ingestion/to_landing/nfz_waiting_times/__init__.py`, `ingestion/to_landing/nfz_waiting_times/extract.py`.

## FE-92 nid_monuments route (PLS-026) `inferred`
- Given the declaration `ingestion/sources/nid_monuments.yaml`
- When its Landing activities run
- Then it behaves as described: NID register of immovable monuments: Landing activities (register PLS-026). NID publishes the register of immovable monuments (register book A) as one PDF list per voivodeship, Warsaw as a list of its own, on https://nid.pl/zasoby/rejestr-zabytkow-zasoby/ ("Wykaz zabytków nieruchomych wpisanych do rejestru zabytków (księga A) - stan na <date>"); the file names carry the date of the list (''<CODE>-rej_<dd.mm.yyyy>.pdf''), so each file is found by its code on that page. One entity per list. landing.inspect the page's link of every list, its Last-Modified against Landing (bulk_file pattern) landing.extract every list through the shared bulk_file pattern (exact bytes, receipt after the file, unchanged bytes skipped), one at a time, 3 s apart; the page is read once per run landing.verify every receipt has its file (bulk_file pattern)

Evidence: `ingestion/to_landing/nid_monuments/__init__.py`.

## FE-93 openalex route (CD-028) `inferred`
- Given the declaration `ingestion/sources/openalex.yaml`
- When its Landing activities run
- Then it behaves as described: OpenAlex Landing activities (code in extract.py; register CD-028). landing.inspect extract.py --mode inspect the newest copy of each entity held, no requests landing.extract extract.py --mode load read works_pl (group_by counts) and institutions_pl, land what changed landing.verify extract.py --mode verify every receipt has its data file (Landing or Archive) OpenAlex Landing: counts of works with an author affiliated in Poland and the Polish institutions, as two bundles of exact API answers (register CD-028, #2996). Route (docs/sources/openalex.md).

Evidence: `ingestion/to_landing/openalex/__init__.py`, `ingestion/to_landing/openalex/extract.py`.

## FE-94 opendata_org route (EX-005) `inferred`
- Given the declaration `ingestion/sources/opendata_org.yaml`
- When its Landing activities run
- Then it behaves as described: OpenData.org Landing activities (code in extract.py). landing.inspect extract.py --mode inspect newest full snapshot in the public bucket vs Landing landing.extract extract.py --mode load lands it when newer (~21 GB, MD5 and SHA-256 checked) landing.verify extract.py --mode verify every receipt has its data file (Landing or Archive) OpenData.org (BrightQuery) Landing: the Senzing-ready full snapshot from the public bucket. Route (docs/sources/opendata_org.md): BrightQuery publishes OpenData.org snapshots in the public Google Cloud Storage bucket ''bq-public-datastore'' under ''opendata/ODO-SENZING-<date>/full/'' as one ZIP (2,496 newline-delimited Senzing JSON files: Organization/, PeopleBusiness/, Locations/). The bucket listing (GCS JSON API, no account) gives each object's size, MD5 and update time, so a run lands the newest full snapshot only when it is newer than Landing.

Evidence: `ingestion/to_landing/opendata_org/__init__.py`, `ingestion/to_landing/opendata_org/extract.py`.

## FE-95 osm_poland route (CD-027) `inferred`
- Given the declaration `ingestion/sources/osm_poland.yaml`
- When its Landing activities run
- Then it behaves as described: OpenStreetMap Poland (CD-027) Landing activities (code in extract.py; route O49: the owner's GitHub release). landing.inspect extract.py --mode inspect the newest osm-poland-* release vs Landing, no download, no writes landing.extract extract.py --mode load each voivodeship extract not landed yet, reduced to tag counts landing.verify extract.py --mode verify every receipt has its data file (Landing or Archive)

Evidence: `ingestion/to_landing/osm_poland/__init__.py`.

## FE-96 otomoto route (CD-034) `inferred`
- Given the declaration `ingestion/sources/otomoto.yaml`
- When its Landing activities run
- Then it behaves as described: OTOMOTO Insights market report: Landing activities (register CD-034, #3264). Each monthly edition is a public Infogram page whose HTML holds the report as JSON in one script statement, ''window.infographicData = {...};''; every edition is one bulk_file entity of the seed list in ingestion/sources/otomoto.yaml (one row per edition month, the page address). Landing, receipts and versions are the shared bulk_file pattern's, with ''reduce: otomoto'' (''reduce_landing'' below): what lands is the JSON object of that statement, byte for byte as the page has it. The rest of the page changes on every request (a per-visitor cookie id in a script and a time stamp on the preview image address; two reads 5 s apart in Dev probe 45813576806 differed only there, the JSON was identical), so a whole-page copy would land on every run; the JSON changes only when OTOMOTO edits the edition.

Evidence: `ingestion/to_landing/otomoto/__init__.py`.

## FE-97 pig_boreholes route (PL-ENV-014) `inferred`
- Given the declaration `ingestion/sources/pig_boreholes.yaml`
- When its Landing activities run
- Then it behaves as described: PIG-PIB CBDG boreholes (register PL-ENV-014) Landing activities: the public WFS of the Central Geological Database, subsystem boreholes, paged. dm.pgi.gov.pl, baza.pgi.gov.pl and www.pgi.gov.pl answer runners with a bot-protection page and are never requested. https://cbdgmapa.pgi.gov.pl/arcgis/services/cbdg_otwory/MapServer/WFSServer (ArcGIS, WFS 2.0.0, listed as a resource of dane.gov.pl dataset 677) publishes one feature type, ''cbdg_otwory:Otwory_wiertnicze_CBDG'': one point per borehole with its CBDG id, name, depth, stratigraphy, drilling purpose and year, elevation, coordinates, location basis, locality, gmina, powiat, voivodeship, archive, inventory number and four flags (core, geophysics, analyses, studies). One entity, ''boreholes''; version = the download time (the service gives none).

Evidence: `ingestion/to_landing/pig_boreholes/__init__.py`.

## FE-98 pse_reports route (PL-ENV-019) `inferred`
- Given the declaration `ingestion/sources/pse_reports.yaml`
- When its Landing activities run
- Then it behaves as described: PSE Reports API v2 (rce-pln, his-wlk-cal) Landing activities (code in extract.py). landing.inspect extract.py --mode inspect business days of the window vs Landing, no downloads landing.extract extract.py --mode load missing days (oldest first), then the newest 7 days again landing.verify extract.py --mode verify every receipt has its data file (Landing or Archive) PSE Reports API v2 Landing: one report for one business day per request, the response's exact bytes. Route (docs/sources/pse_reports.md, register PL-ENV-019). ''GET https://api.raporty.pse.pl/api/<report>'' with ''$filter=business_date eq 'YYYY-MM-DD''' answers ''{"value": [...]}'', one row per 15-minute period of the day, at most 100 rows a page; a longer answer continues through ''nextLink'' (an ''$after'' cursor).

Evidence: `ingestion/to_landing/pse_reports/__init__.py`, `ingestion/to_landing/pse_reports/extract.py`.

## FE-99 pzh_epimeld route (PLS-019) `inferred`
- Given the declaration `ingestion/sources/pzh_epimeld.yaml`
- When its Landing activities run
- Then it behaves as described: NIZP PZH-PIB EPIMELD annual bulletins: Landing activities (register PLS-019). The EPIMELD index https://wwwold.pzh.gov.pl/oldpage/epimeld/index_p.html (robots.txt 404) links the annual bulletins "Choroby zakaźne i zatrucia w Polsce w <year> roku" as ''<year>/Ch_<year>.pdf'' (1999 on) and, until 2013, partial updates ''Ch_<year>a.pdf''. Entity = one bulletin from FIRST_EDITION on, ''ch_<year>''; version = the file's Last-Modified, a new copy only when the SHA-256 changed. The updates are not landed: they reprint single changed rows without the column headers, so they do not carry the bulletin's table (docs/sources/pzh_epimeld.md); the inspect annotation lists them. Restart unit: one bulletin.

Evidence: `ingestion/to_landing/pzh_epimeld/__init__.py`.

## FE-100 radon route (PLS-023) `inferred`
- Given the declaration `ingestion/sources/radon.yaml`
- When its Landing activities run
- Then it behaves as described: RAD-on (OPI PIB) Landing activities: POL-on institutions and study programmes from the RAD-on open-data API. landing.inspect Landing per resource (held copies, records) and one small request per resource for the count the API reports (''pagination.maxCount''); nothing is landed landing.extract extract.py: every page of each resource, one request at a time with a pause, each record reduced to the resource's allowlist of non-person fields before it lands (docs/sources/radon.md); a resource lands only when its records changed landing.verify every receipt has its file (bulk_file pattern)

Evidence: `ingestion/to_landing/radon/__init__.py`.

## FE-101 release_calendars route (TP-010, TP-011, TP-014) `inferred`
- Given the declaration `ingestion/sources/release_calendars.yaml`
- When its Landing activities run
- Then it behaves as described: Official release calendars Landing activities (topics, O32): Eurostat euro indicators, GUS, ECB. landing.extract one bulk_file entity per calendar page or window, built here from the run date: eurostat_euro_indicators the release calendar's JSON feed (''/eurostat/o/calendars/eventsJson'', euro indicators only), 14 days back to 90 days ahead gus_day_<YYYYMMDD> GUS ''kalendarium'' day pages (stat.gov.pl/kalendarium/DD-MM-YYYY.html), 7 days back to 45 days ahead; GUS has no machine-readable calendar ecb_statistical ECB statistical calendar (HTML list of forthcoming releases) ecb_meetings ECB Governing Council meeting calendar (HTML) One request per page and run, 1 second apart (ECB robots.txt asks for a 5-second crawl delay: its two pages come last, 5 seconds apart). A page that is unchanged is not written again.

Evidence: `ingestion/to_landing/release_calendars/__init__.py`.

## FE-102 rpwdl route (PLS-020) `inferred`
- Given the declaration `ingestion/sources/rpwdl.yaml`
- When its Landing activities run
- Then it behaves as described: RPWDL register files: Landing activities (register PLS-020). The 18 ZIPs are declared in ingestion/sources/rpwdl.yaml and land through the shared bulk_file pattern. This module adds a pause between the downloads (the endpoint builds each ZIP on request; one request at a time, 5 s apart) and keeps one register state per year (#3139): each ZIP is declared with ''years: {from: 2026, open: 1}'', so its entity is ''<register>_<state>_<year>'' (the current year, Europe/Warsaw). Every run downloads the current year's 18 ZIPs and writes a copy only when its SHA-256 differs from the newest copy of that year; a past year is closed and never downloaded again, so its newest copy (the last load of that year) stays as the year-end state. A past year without a copy stays empty: today's register is not that year's state, so it is never downloaded into a past year.

Evidence: `ingestion/to_landing/rpwdl/__init__.py`.

## FE-103 rspo route (PLS-021) `inferred`
- Given the declaration `ingestion/sources/rspo.yaml`
- When its Landing activities run
- Then it behaves as described: RSPO school lists: Landing activities (register PLS-021). The Ministry of National Education publishes the list of schools and educational institutions of the school register (RSPO, data of the SIO module "Placówki") once a year on dane.gov.pl, dataset 839 "Wykaz szkół i placówek oświatowych": one XLSX resource per reference date 30 September, titled "Wykaz szkół i placówek oświatowych wg stanu bazy SIO na 30.09.<year>" (2020-2025 on 26 Nov 2026, one sheet "Arkusz1", 58 columns, about 55,600 rows). The resource list is read once per run from the portal's public API (''/1.4/datasets/839/resources'', no key). Entity = one reference year (''school_list_<year>''); version = the file's Last-Modified. A file is downloaded only when its URL is not landed yet: the portal stores every upload under a new dated path (''/media/resources/<yyyymmdd>/...''), so a corrected file is a new URL.

Evidence: `ingestion/to_landing/rspo/__init__.py`.

## FE-104 sdds_calendar route (TP-012, TP-013) `inferred`
- Given the declaration `ingestion/sources/sdds_calendar.yaml`
- When its Landing activities run
- Then it behaves as described: SDDS advance release calendar Landing activities (register TP-012 NBP, TP-013 Ministry of Finance). GUS, the SDDS national coordinator, links the year's calendar workbook from PAGE. The file name carries the calendar year and the update date (''sdds_kalendarz_upowszechniania_danych_w_2026_r_25_11_2026.xlsx'', Dev probe 45963679231; since 7 Dec 2026 without ''_r'' and with a short date, ''..._w_2026_0712.xlsx'', Dev probe 48401784923), so the link is read from the page on every run: entity ''calendar_<year>'', so a year keeps its files when the next year's workbook replaces it on the page. Two links of one year on the page, or none at all, fail inspect and extract (never a silent first pick). Version = download time (no Last-Modified or ETag); a copy lands only when its SHA-256 changed (bulk_file pattern). Two requests per run, PAUSE seconds apart; robots.txt of stat.gov.pl allows all.

Evidence: `ingestion/to_landing/sdds_calendar/__init__.py`.

## FE-105 sejm route (PLG-024) `inferred`
- Given the declaration `ingestion/sources/sejm.yaml`
- When its Landing activities run
- Then it behaves as described: Sejm API Landing activities (register PLG-024): terms 9 and 10 of https://api.sejm.gov.pl/sejm. Entities (one JSON answer each, landed by the shared bulk_file pattern: exact bytes, parsed before landing, receipt after the file, unchanged bytes skipped; the API sends no Last-Modified, so version = download time): terms /sejm/term: every term with its prints count (read every run) term<t>_proceedings /sejm/term<t>/proceedings: sittings with their dates term<t>_voting_days /sejm/term<t>/votings: days with votes (sitting, date, number of votings) term<t>_prints /sejm/term<t>/prints: every print of the term (no paging: one answer) term<t>_votings_<sitting> /sejm/term<t>/votings/<sitting>: every voting of one sitting with its totals term10_mps /sejm/term10/MP, reduced before Landing to the allowlist of MP_FIELDS (no names, birth data, e-mails, professions or photos ever land) Term 9 has …

Evidence: `ingestion/to_landing/sejm/__init__.py`.

## FE-106 senat route (PLG-025) `inferred`
- Given the declaration `ingestion/sources/senat.yaml`
- When its Landing activities run
- Then it behaves as described: Senate of the Republic of Poland (register PLG-025): Landing activities, route authorized by decision O50. Owner route of 30 Nov 2026 (O50, #3241): a polite weekly read of the server-rendered public pages of www.senat.gov.pl that robots.txt allows, term XI only; the dane.gov.pl XML (an index of per-vote CSVs under /gfx/) is not read. One connection, one request at a time, at least 1.1 seconds after the previous request ended, a clear user agent; robots.txt is read first in every run and each URL is checked against it (never /gfx/ or /pdf/). HTTP 401/403/429 or a bot-protection page stops the run and is not retried; 5xx and network errors are retried twice (30 and 90 s), then the run stops. Every run is bounded (MAX_REQUESTS, MAX_MINUTES) and resumable.

Evidence: `ingestion/to_landing/senat/__init__.py`.

## FE-107 sw_statistics route (PLG-032) `inferred`
- Given the declaration `ingestion/sources/sw_statistics.yaml`
- When its Landing activities run
- Then it behaves as described: Prison Service statistics: Landing activities (register PLG-032, sw.gov.pl). The Central Board of the Prison Service lists its statistics on one page, LISTING: every monthly workbook ("Informacja statystyczna", tables 1-42) is a link to an .xlsx file whose text is the report month ("październik 2026 r.", "wrzesień 2020r."), from September 2020; a corrected workbook of a month is a second link "<month> <year> r. korekta tabl. <n>" and holds the whole workbook again (Dev probe 46468688690: every table present). The file addresses are not identifiers (hash names under migrated-assets, dated folders with "_0" suffixes), so entity = the report month (YYYY-MM) read from the link text, and a month's file = its correction when there is one, else its workbook; two corrections of one month, or a link text with a month name in another shape, fail Landing instead of being guessed.

Evidence: `ingestion/to_landing/sw_statistics/__init__.py`.

## FE-108 ted_notices route (PLG-023) `inferred`
- Given the declaration `ingestion/sources/ted_notices.yaml`
- When its Landing activities run
- Then it behaves as described: TED notices (Poland) Landing activities (code in extract.py). landing.inspect extract.py --mode inspect publication days of the window vs Landing, no downloads landing.extract extract.py --mode load missing days (oldest first), then the newest days again landing.verify extract.py --mode verify every receipt has its data file (Landing or Archive) TED notices (Poland) Landing: the TED Search API answers for notices of Polish buyers, one publication day at a time. Route (docs/sources/ted_notices.md, register PLG-023). The Search API (''POST /v3/notices/search'', anonymous) answers an expert query with chosen fields of the published notices; the query here is ''buyer-country=POL AND publication-date=<day>''.

Evidence: `ingestion/to_landing/ted_notices/__init__.py`, `ingestion/to_landing/ted_notices/extract.py`.

## FE-109 ulc_airports route (PL-ENV-026) `inferred`
- Given the declaration `ingestion/sources/ulc_airports.yaml`
- When its Landing activities run
- Then it behaves as described: ULC airport traffic statistics: Landing activities (register PL-ENV-026). The Civil Aviation Authority (Urząd Lotnictwa Cywilnego) lists on one page every quarterly PDF "statystyki wg portów lotniczych" (passengers and passenger flight operations per Polish airport, Q1 2010 on). The PDF paths differ per release, so the listing page is the entry. Entity = the reporting quarter (''<year>_q<n>'') read from the link text ("Pierwszy kwartał 2026 r.", "Cały 2020 rok" = Q4, "Drugi kwartał 2017-2019" = Q2 2019); version = the file's Last-Modified, a new copy only when the SHA-256 changed.

Evidence: `ingestion/to_landing/ulc_airports/__init__.py`.

## FE-110 unece route (GL-038) `inferred`
- Given the declaration `ingestion/sources/unece.yaml`
- When its Landing activities run
- Then it behaves as described: UNECE Landing activities (code in extract.py). landing.inspect extract.py --mode inspect tables of the PXWeb folders vs Landing, no data requests landing.extract extract.py --mode load missing tables, then tables updated since their landed copy landing.verify extract.py --mode verify every receipt has its data file (Landing or Archive) UNECE Landing: the tables of the UNECE Statistical Database (PXWeb) economic statistics, from its PXWeb API. Route (docs/sources/unece.md): the database publishes no bulk files (the PX files are not served) and its PXWeb API v1 answers data only to POST queries, so this small extractor replaces the bulk_file pattern.

Evidence: `ingestion/to_landing/unece/__init__.py`, `ingestion/to_landing/unece/extract.py`.

## FE-111 uprp_statistics route (EX-001) `inferred`
- Given the declaration `ingestion/sources/uprp_statistics.yaml`
- When its Landing activities run
- Then it behaves as described: UPRP industrial-property statistics: Landing activities (register EX-001). The Patent Office of the Republic of Poland links its annual reports on https://uprp.gov.pl/pl/publikacje/raport-roczny-uprp (30 PDF files for 2003 to 2025; from 2019 a Polish and an English edition, link texts "2025 (wersja polska)" and "2025 (wersja angielska)", before that one file a year, link text "2018"). The file addresses follow no pattern ("Raport%20roczny%202024_0.pdf", "raport_roczny_2018.pdf", a dated folder for 2025), so the page is the entry. Only the Polish reports from FIRST_YEAR are landed: they end with the statistics tables Bronze reads (ingestion/to_bronze/uprp_statistics/); the 2003 to 2018 reports have other layouts and the English editions repeat the Polish figures (docs/sources/uprp_statistics.md). Entity = one report (''raport_<year>''), version = the file's Last-Modified.

Evidence: `ingestion/to_landing/uprp_statistics/__init__.py`.

## FE-112 ure_prices route (PL-ENV-020) `inferred`
- Given the declaration `ingestion/sources/ure_prices.yaml`
- When its Landing activities run
- Then it behaves as described: ure_prices Landing: the shared bulk_file pattern (declared by extraction.kind), paced, with one reduction. ure.gov.pl ends every page with two HTML comments written at request time, the render time and a buffer digest (''</html><!-- 0.029747 / WebAdministrator (26.11.2026 10:16) //--><!-- GZIP Buffer 648afb…//-->''), so two downloads of an unchanged page never have the same bytes (Dev probe 45790234209: two GETs 4 s apart differed only there). ''reduce_landing'' (''reduce: ure_prices'' in the declaration) removes exactly that trailer and nothing else; every byte of the page up to ''</html>'' is landed as served, and a page without the trailer is landed unchanged. Without it every run would land a new copy of every page and Bronze would load it again.

Evidence: `ingestion/to_landing/ure_prices/__init__.py`.

## FE-113 uzp_bzp route (PLG-022) `inferred`
- Given the declaration `ingestion/sources/uzp_bzp.yaml`
- When its Landing activities run
- Then it behaves as described: e-Zamówienia BZP (contract and result notices) Landing activities (code in extract.py). landing.inspect extract.py --mode inspect publication days of the window vs Landing, no downloads landing.extract extract.py --mode load missing days (oldest first), then the newest days again landing.verify extract.py --mode verify every receipt has its data file (Landing or Archive) e-Zamówienia BZP Landing: contract and result notices of the BZP read API, one publication day and type at a time. Route (docs/sources/uzp_bzp.md, register PLG-022).

Evidence: `ingestion/to_landing/uzp_bzp/__init__.py`, `ingestion/to_landing/uzp_bzp/extract.py`.

## FE-114 wikidata route (CD-026) `inferred`
- Given the declaration `ingestion/sources/wikidata.yaml`
- When its Landing activities run
- Then it behaves as described: Wikidata Landing activities: Polish territorial units by TERC code (P1653) from the Wikidata Query Service. landing.inspect Landing per entity (held copies, newest) and one tiny ASK query that the endpoint answers; the selections themselves are not run (no validator to compare: load compares the SHA-256) landing.extract one SPARQL query per entity of queries.rq (units, population, area, coordinates, website, names), one at a time with a pause, through the shared bulk_file pattern (exact JSON bytes, parsed before landing, receipt after the file, unchanged bytes skipped); each answer is about 1-2.5 MB and takes under 10 s landing.verify every receipt has its file (bulk_file pattern) The user agent names the project and its website, as Wikimedia's User-Agent policy asks.

Evidence: `ingestion/to_landing/wikidata/__init__.py`.

## FE-115 wikimedia_pageviews route (CD-025) `inferred`
- Given the declaration `ingestion/sources/wikimedia_pageviews.yaml`
- When its Landing activities run
- Then it behaves as described: Wikimedia pageviews Landing activities: daily views of the Wikipedia articles listed per topic. landing.extract one bulk_file entity per wiki_article row of warehouse/seeds/topic_signal.csv (value ''<lang>:<Title>''): the REST API's per-article daily user views, all access, up to yesterday (UTC); 455 days on the first landing, 14 days afterwards (Silver keeps the newest value per day) landing.inspect what Landing holds per entity (no requests) landing.verify every receipt has its file (bulk_file pattern) A renamed or deleted article (HTTP 404) is a warning, not a failure (gold.topic_quality lists topics without signals).

Evidence: `ingestion/to_landing/wikimedia_pageviews/__init__.py`.

## FE-116 wody_polskie_apgw route (PL-ENV-013) `inferred`
- Given the declaration `ingestion/sources/wody_polskie_apgw.yaml`
- When its Landing activities run
- Then it behaves as described: Wody Polskie aPGW planning geodatabase: Landing activities (register PL-ENV-013, #3313). Państwowe Gospodarstwo Wodne Wody Polskie publish the spatial database of the update of the river basin management plans (aPGW) on dane.gov.pl, dataset 599 "Baza danych przestrzennych aktualizacji planów gospodarowania wodami" (CC BY 4.0): one File Geodatabase ZIP per plan cycle, today ''Geobaza_2aPGW_ver_20230915.gdb.zip'' (the 2nd update, 2023 edition; 307,606,332 bytes, Last-Modified 20 Dec 2023, resource dated 2023-12-20). The resource list is read once per run from the portal's public API (''/1.4/datasets/599/resources'', no key). Entity = the plan cycle's geodatabase, ''geobaza_<n>apgw'' from the file name (''Geobaza_2aPGW_…'' → ''geobaza_2apgw''); version = the file's Last-Modified (the receipt keeps the ETag and the URL).

Evidence: `ingestion/to_landing/wody_polskie_apgw/__init__.py`.

## FE-117 world_bank_gem route (GL-006) `inferred`
- Given the declaration `ingestion/sources/world_bank_gem.yaml`
- When its Landing activities run
- Then it behaves as described: World Bank GEM Landing activities (code in extract.py). landing.inspect extract.py --mode inspect declared series of source 15 vs Landing, no downloads landing.extract extract.py --mode load missing series, then series older than the source's lastupdated landing.verify extract.py --mode verify every receipt has its data file (Landing or Archive) World Bank GEM Landing: every Global Economic Monitor series (API source 15) for every economy it lists. Route (docs/sources/world_bank_gem.md; decision of 12 Nov 2026: the World Bank API like world_bank_icp). The GEM bulk file on DataBank (GemDataEXTR.zip) was last modified in March 2024 while the source was updated on 2026-09-08, so it is stale; the API serves the current data.

Evidence: `ingestion/to_landing/world_bank_gem/__init__.py`, `ingestion/to_landing/world_bank_gem/extract.py`.

## FE-118 world_bank_icp route (GL-011) `inferred`
- Given the declaration `ingestion/sources/world_bank_icp.yaml`
- When its Landing activities run
- Then it behaves as described: World Bank ICP Landing activities (code in extract.py). landing.inspect extract.py --mode inspect series of source 90 vs Landing, no downloads landing.extract extract.py --mode load missing series, then series older than the source's lastupdated landing.verify extract.py --mode verify every receipt has its data file (Landing or Archive) World Bank ICP Landing: the ICP 2021 database (source 90) from the World Bank API v2. Route (docs/sources/world_bank_icp.md): DataBank publishes no bulk file for ICP, so the entity is one series of source 90 (48 series, about 1.2 million observations in all) for every economy and year: ''/v2/sources/90/country/all/series/<id>/time/all?format=json&per_page=50000''. A series larger than one page lands one file per page (''series_<id>_p<n>''); usually one.

Evidence: `ingestion/to_landing/world_bank_icp/__init__.py`, `ingestion/to_landing/world_bank_icp/extract.py`.

## FE-119 xbrl_filings route (CD-013) `inferred`
- Given the declaration `ingestion/sources/xbrl_filings.yaml`
- When its Landing activities run
- Then it behaves as described: filings.xbrl.org Landing activities: ESEF annual financial reports of Polish issuers (register CD-013). XBRL International's repository of ESEF filings offers a JSON:API (https://filings.xbrl.org/docs/api, no key). Two kinds of entity are landed: ''filings_pl'' the list of Polish filings with their issuers (''/api/filings?filter[country]=PL'' with ''include=entity'', one page of up to 1,000 filings, sorted by date added), the exact response, through the shared bulk_file pattern; version = download time, unchanged bytes are skipped. ''facts_<fxo_id>'' per filing, the facts of the selected concepts (CONCEPTS) from the filing's xBRL-JSON document (''json_url'').

Evidence: `ingestion/to_landing/xbrl_filings/__init__.py`.

## FE-120 zus_psz route (PLS-009) `inferred`
- Given the declaration `ingestion/sources/zus_psz.yaml`
- When its Landing activities run
- Then it behaves as described: ZUS statistical portal Landing activities (register PLS-009, psz.zus.pl). The portal's category pages link one XLSX per topic table and period under ''/documents/493365/<folder>/<file name>.xlsx/<uuid>''; the folder id is stable for a topic table across years (a "family"), the file name carries the period. A curated list of families is landed (FAMILIES): the December old-age pension tables (number of pensioners by age and sex, average pension by sex), insured persons (pension insurance by age and sex; sickness insurance by voivodeship; health insurance monthly; foreign citizens monthly), active contribution payers by voivodeship and sickness absence by voivodeship. Entity = family × period (''<family>_<year>'' or ''<family>_<year>_q<n>''), version = the file's Last-Modified (written only when the SHA-256 changed, so a corrected file lands as a new version).

Evidence: `ingestion/to_landing/zus_psz/__init__.py`.

## FE-121 zus_yearbook route (PLS-010) `inferred`
- Given the declaration `ingestion/sources/zus_yearbook.yaml`
- When its Landing activities run
- Then it behaves as described: ZUS social insurance yearbook Landing activities (register PLS-010, Rocznik Statystyczny Ubezpieczeń Społecznych). ZUS publishes the yearbook every three years as one PDF per edition on https://www.zus.pl/baza-wiedzy/statystyka/rocznik-statystyczny-ubezpieczen-spolecznych (no XLSX, CSV or API; Dev probe 43326914693). The page links each edition under ''/documents/10182/167642/<file name>.pdf/<uuid>''; the file name carries the edition's years (''Rocznik statystyczny 2021_2023.pdf''). Entity = one Polish edition, ''rocznik_<first year>_<last year>''; version = the file's Last-Modified (download time when absent), written only when the SHA-256 changed. Editions before FIRST_EDITION, the English copies ("Statistical Yearbook ...") and the 1996-1998 "Informacja statystyczna" are not landed. Restart unit: one edition.

Evidence: `ingestion/to_landing/zus_yearbook/__init__.py`.

## FE-122 Sources with no own Landing code `observed`
- Given a declaration with `extraction.kind: bulk_file` and no package under `to_landing/`
- When its Landing activities run
- Then the shared pattern (FE-02 to FE-05, FE-11 to FE-17) does the work from the declaration alone

Evidence: 54 declarations: bis, ecb, faostat, gleif, gugik_bdot10k, gugik_prg, gugik_prng, gunb_rwdz, gus_exam_results, gus_nsp2021, gus_psr2020, ilostat, itu_datahub, knf_banking, knf_entities, kprm_work_list, krus, mf_biala_lista, mf_public_debt, mf_state_budget, mf_treasury_debt, nbp_banking, nbp_bop, nbp_financial, nbp_interest_rates, nbp_markets, nbp_monetary, nbp_monetary_policy, nbp_payments, nbp_prices, nbp_reserves, news_feeds, oecd, owid, pig_midas, pkw, policja_statistics, un_sdg, un_wpp, unctad, undata, undp_hdr, unesco_uis, unhcr, uokik_decisions, who, wipo_ip_stats, world_bank_edstats, world_bank_es, world_bank_findex, world_bank_ids, world_bank_wdi, world_bank_wgi, wto_stats.


## Code paths and covering requirements

| Path | Requirements |
|---|---|
| `ingestion/common/gtfs.py` | FE-23 |
| `ingestion/common/gus_publications.py` | FE-22 |
| `ingestion/common/landing_write.py` | FE-20, FE-04, FE-05 |
| `ingestion/common/r2.py` | FE-24, FE-25 |
| `ingestion/common/report.py` | FE-26 |
| `ingestion/common/report_lists.py` | FE-21 |
| `ingestion/common/robots.py` | FE-18, FE-19 |
| `ingestion/common/s3_retry.py` | FE-24 |
| `ingestion/sources/bis.yaml` (no own code) | FE-122 |
| `ingestion/sources/ecb.yaml` (no own code) | FE-122 |
| `ingestion/sources/faostat.yaml` (no own code) | FE-122 |
| `ingestion/sources/gleif.yaml` (no own code) | FE-122 |
| `ingestion/sources/gugik_bdot10k.yaml` (no own code) | FE-122 |
| `ingestion/sources/gugik_prg.yaml` (no own code) | FE-122 |
| `ingestion/sources/gugik_prng.yaml` (no own code) | FE-122 |
| `ingestion/sources/gunb_rwdz.yaml` (no own code) | FE-122 |
| `ingestion/sources/gus_exam_results.yaml` (no own code) | FE-122 |
| `ingestion/sources/gus_nsp2021.yaml` (no own code) | FE-122 |
| `ingestion/sources/gus_psr2020.yaml` (no own code) | FE-122 |
| `ingestion/sources/ilostat.yaml` (no own code) | FE-122 |
| `ingestion/sources/itu_datahub.yaml` (no own code) | FE-122 |
| `ingestion/sources/knf_banking.yaml` (no own code) | FE-122 |
| `ingestion/sources/knf_entities.yaml` (no own code) | FE-122 |
| `ingestion/sources/kprm_work_list.yaml` (no own code) | FE-122 |
| `ingestion/sources/krus.yaml` (no own code) | FE-122 |
| `ingestion/sources/mf_biala_lista.yaml` (no own code) | FE-122 |
| `ingestion/sources/mf_public_debt.yaml` (no own code) | FE-122 |
| `ingestion/sources/mf_state_budget.yaml` (no own code) | FE-122 |
| `ingestion/sources/mf_treasury_debt.yaml` (no own code) | FE-122 |
| `ingestion/sources/nbp_banking.yaml` (no own code) | FE-122 |
| `ingestion/sources/nbp_bop.yaml` (no own code) | FE-122 |
| `ingestion/sources/nbp_financial.yaml` (no own code) | FE-122 |
| `ingestion/sources/nbp_interest_rates.yaml` (no own code) | FE-122 |
| `ingestion/sources/nbp_markets.yaml` (no own code) | FE-122 |
| `ingestion/sources/nbp_monetary.yaml` (no own code) | FE-122 |
| `ingestion/sources/nbp_monetary_policy.yaml` (no own code) | FE-122 |
| `ingestion/sources/nbp_payments.yaml` (no own code) | FE-122 |
| `ingestion/sources/nbp_prices.yaml` (no own code) | FE-122 |
| `ingestion/sources/nbp_reserves.yaml` (no own code) | FE-122 |
| `ingestion/sources/news_feeds.yaml` (no own code) | FE-122 |
| `ingestion/sources/oecd.yaml` (no own code) | FE-122 |
| `ingestion/sources/owid.yaml` (no own code) | FE-122 |
| `ingestion/sources/pig_midas.yaml` (no own code) | FE-122 |
| `ingestion/sources/pkw.yaml` (no own code) | FE-122 |
| `ingestion/sources/policja_statistics.yaml` (no own code) | FE-122 |
| `ingestion/sources/un_sdg.yaml` (no own code) | FE-122 |
| `ingestion/sources/un_wpp.yaml` (no own code) | FE-122 |
| `ingestion/sources/unctad.yaml` (no own code) | FE-122 |
| `ingestion/sources/undata.yaml` (no own code) | FE-122 |
| `ingestion/sources/undp_hdr.yaml` (no own code) | FE-122 |
| `ingestion/sources/unesco_uis.yaml` (no own code) | FE-122 |
| `ingestion/sources/unhcr.yaml` (no own code) | FE-122 |
| `ingestion/sources/uokik_decisions.yaml` (no own code) | FE-122 |
| `ingestion/sources/who.yaml` (no own code) | FE-122 |
| `ingestion/sources/wipo_ip_stats.yaml` (no own code) | FE-122 |
| `ingestion/sources/world_bank_edstats.yaml` (no own code) | FE-122 |
| `ingestion/sources/world_bank_es.yaml` (no own code) | FE-122 |
| `ingestion/sources/world_bank_findex.yaml` (no own code) | FE-122 |
| `ingestion/sources/world_bank_ids.yaml` (no own code) | FE-122 |
| `ingestion/sources/world_bank_wdi.yaml` (no own code) | FE-122 |
| `ingestion/sources/world_bank_wgi.yaml` (no own code) | FE-122 |
| `ingestion/sources/wto_stats.yaml` (no own code) | FE-122 |
| `ingestion/to_landing/__init__.py` | FE-10 |
| `ingestion/to_landing/arimr_payments/__init__.py` | FE-28 |
| `ingestion/to_landing/barometr_zawodow/__init__.py` | FE-29 |
| `ingestion/to_landing/cckp_era5/__init__.py` | FE-30 |
| `ingestion/to_landing/cckp_era5/extract.py` | FE-30 |
| `ingestion/to_landing/ceidg/__init__.py` | FE-31 |
| `ingestion/to_landing/ceidg/extract.py` | FE-31 |
| `ingestion/to_landing/cepik/__init__.py` | FE-32 |
| `ingestion/to_landing/cez_ari/__init__.py` | FE-33 |
| `ingestion/to_landing/cez_care_reports/__init__.py` | FE-34 |
| `ingestion/to_landing/cez_open_data/__init__.py` | FE-35 |
| `ingestion/to_landing/cez_registers/__init__.py` | FE-36 |
| `ingestion/to_landing/cie_sio/__init__.py` | FE-37 |
| `ingestion/to_landing/companies_house/__init__.py` | FE-38 |
| `ingestion/to_landing/crossref/__init__.py` | FE-39 |
| `ingestion/to_landing/dane_gov_pl/__init__.py` | FE-40 |
| `ingestion/to_landing/dane_gov_pl/extract.py` | FE-40 |
| `ingestion/to_landing/eea/__init__.py` | FE-41 |
| `ingestion/to_landing/eli_pl/__init__.py` | FE-42 |
| `ingestion/to_landing/entsog/__init__.py` | FE-43 |
| `ingestion/to_landing/entsog/extract.py` | FE-43 |
| `ingestion/to_landing/epo_statistics/__init__.py` | FE-44 |
| `ingestion/to_landing/eurostat/__init__.py` | FE-45 |
| `ingestion/to_landing/eurostat/extract.py` | FE-45 |
| `ingestion/to_landing/eurostat/inventory.py` | FE-45 |
| `ingestion/to_landing/eurostat/structure.py` | FE-45 |
| `ingestion/to_landing/gddkia_gpr/__init__.py` | FE-46 |
| `ingestion/to_landing/gddkia_mop/__init__.py` | FE-47 |
| `ingestion/to_landing/gdelt/__init__.py` | FE-48 |
| `ingestion/to_landing/gdos_crfop/__init__.py` | FE-49 |
| `ingestion/to_landing/gios_air_quality/__init__.py` | FE-50 |
| `ingestion/to_landing/gios_air_quality/archive.py` | FE-50 |
| `ingestion/to_landing/gios_groundwater/__init__.py` | FE-51 |
| `ingestion/to_landing/gios_surface_water/__init__.py` | FE-52 |
| `ingestion/to_landing/gis_sanitary/__init__.py` | FE-53 |
| `ingestion/to_landing/gpw_ebi/__init__.py` | FE-54 |
| `ingestion/to_landing/gtfs_gdansk/__init__.py` | FE-55 |
| `ingestion/to_landing/gtfs_krakow/__init__.py` | FE-56 |
| `ingestion/to_landing/gtfs_poznan/__init__.py` | FE-57 |
| `ingestion/to_landing/gtfs_wroclaw/__init__.py` | FE-58 |
| `ingestion/to_landing/gugik_egib/__init__.py` | FE-59 |
| `ingestion/to_landing/gugik_nmt/__init__.py` | FE-60 |
| `ingestion/to_landing/gugik_orto/__init__.py` | FE-61 |
| `ingestion/to_landing/gus_bdl/__init__.py` | FE-62 |
| `ingestion/to_landing/gus_bdl/api.py` | FE-62 |
| `ingestion/to_landing/gus_bdl/inspect.py` | FE-62 |
| `ingestion/to_landing/gus_bdl/metadata.py` | FE-62 |
| `ingestion/to_landing/gus_bdl/refresh.py` | FE-62 |
| `ingestion/to_landing/gus_bdl/verify.py` | FE-62 |
| `ingestion/to_landing/gus_bdl/web_export.py` | FE-62 |
| `ingestion/to_landing/gus_bdl/web_packages.py` | FE-62 |
| `ingestion/to_landing/gus_culture/__init__.py` | FE-63 |
| `ingestion/to_landing/gus_culture_participation/__init__.py` | FE-64 |
| `ingestion/to_landing/gus_dbw/__init__.py` | FE-65 |
| `ingestion/to_landing/gus_dbw/extract.py` | FE-65 |
| `ingestion/to_landing/gus_health/__init__.py` | FE-66 |
| `ingestion/to_landing/gus_strateg/__init__.py` | FE-67 |
| `ingestion/to_landing/gus_strateg/extract.py` | FE-67 |
| `ingestion/to_landing/gus_teryt/__init__.py` | FE-68 |
| `ingestion/to_landing/gus_teryt/extract.py` | FE-68 |
| `ingestion/to_landing/gus_tourism/__init__.py` | FE-69 |
| `ingestion/to_landing/imgw_api/__init__.py` | FE-70 |
| `ingestion/to_landing/imgw_archive/__init__.py` | FE-71 |
| `ingestion/to_landing/internet_gov_broadband/__init__.py` | FE-72 |
| `ingestion/to_landing/irena_stat/__init__.py` | FE-73 |
| `ingestion/to_landing/irena_stat/extract.py` | FE-73 |
| `ingestion/to_landing/kgpsp_interventions/__init__.py` | FE-74 |
| `ingestion/to_landing/knf_espi/__init__.py` | FE-75 |
| `ingestion/to_landing/knf_pensions/__init__.py` | FE-76 |
| `ingestion/to_landing/knf_warnings/__init__.py` | FE-77 |
| `ingestion/to_landing/knf_warnings/extract.py` | FE-77 |
| `ingestion/to_landing/kowr_markets/__init__.py` | FE-78 |
| `ingestion/to_landing/lasy_bdl/__init__.py` | FE-79 |
| `ingestion/to_landing/mf_jst_budgets/__init__.py` | FE-80 |
| `ingestion/to_landing/mrirw_zsrir/__init__.py` | FE-81 |
| `ingestion/to_landing/mrpips_social_assistance/__init__.py` | FE-82 |
| `ingestion/to_landing/mrpips_unemployment/__init__.py` | FE-83 |
| `ingestion/to_landing/ms_isws/__init__.py` | FE-84 |
| `ingestion/to_landing/ms_krs/__init__.py` | FE-85 |
| `ingestion/to_landing/ms_krs/extract.py` | FE-85 |
| `ingestion/to_landing/mz_health_bulletin/__init__.py` | FE-86 |
| `ingestion/to_landing/nbp/__init__.py` | FE-87 |
| `ingestion/to_landing/nbp/extract.py` | FE-87 |
| `ingestion/to_landing/nfz_contracts/__init__.py` | FE-88 |
| `ingestion/to_landing/nfz_contracts/extract.py` | FE-88 |
| `ingestion/to_landing/nfz_pharmacy_refunds/__init__.py` | FE-89 |
| `ingestion/to_landing/nfz_pharmacy_refunds/extract.py` | FE-89 |
| `ingestion/to_landing/nfz_services/__init__.py` | FE-90 |
| `ingestion/to_landing/nfz_services/extract.py` | FE-90 |
| `ingestion/to_landing/nfz_waiting_times/__init__.py` | FE-91 |
| `ingestion/to_landing/nfz_waiting_times/extract.py` | FE-91 |
| `ingestion/to_landing/nid_monuments/__init__.py` | FE-92 |
| `ingestion/to_landing/openalex/__init__.py` | FE-93 |
| `ingestion/to_landing/openalex/extract.py` | FE-93 |
| `ingestion/to_landing/opendata_org/__init__.py` | FE-94 |
| `ingestion/to_landing/opendata_org/extract.py` | FE-94 |
| `ingestion/to_landing/osm_poland/__init__.py` | FE-95 |
| `ingestion/to_landing/osm_poland/extract.py` | FE-95 |
| `ingestion/to_landing/otomoto/__init__.py` | FE-96 |
| `ingestion/to_landing/patterns/__init__.py` | FE-10 |
| `ingestion/to_landing/patterns/bulk_file.py` | FE-11, FE-12, FE-13, FE-14, FE-15, FE-16, FE-02, FE-03, FE-04, FE-05, FE-06, FE-07 |
| `ingestion/to_landing/patterns/manual_drop.py` | FE-17, FE-09 |
| `ingestion/to_landing/patterns/seeded.py` | SD-DEC-16 |
| `ingestion/to_landing/pig_boreholes/__init__.py` | FE-97 |
| `ingestion/to_landing/pse_reports/__init__.py` | FE-98 |
| `ingestion/to_landing/pse_reports/extract.py` | FE-98 |
| `ingestion/to_landing/pzh_epimeld/__init__.py` | FE-99 |
| `ingestion/to_landing/radon/__init__.py` | FE-100 |
| `ingestion/to_landing/radon/extract.py` | FE-100 |
| `ingestion/to_landing/release_calendars/__init__.py` | FE-101 |
| `ingestion/to_landing/rpwdl/__init__.py` | FE-102 |
| `ingestion/to_landing/rspo/__init__.py` | FE-103 |
| `ingestion/to_landing/sdds_calendar/__init__.py` | FE-104 |
| `ingestion/to_landing/sejm/__init__.py` | FE-105 |
| `ingestion/to_landing/senat/__init__.py` | FE-106 |
| `ingestion/to_landing/senat/pages.py` | FE-106 |
| `ingestion/to_landing/sw_statistics/__init__.py` | FE-107 |
| `ingestion/to_landing/ted_notices/__init__.py` | FE-108 |
| `ingestion/to_landing/ted_notices/extract.py` | FE-108 |
| `ingestion/to_landing/ulc_airports/__init__.py` | FE-109 |
| `ingestion/to_landing/unece/__init__.py` | FE-110 |
| `ingestion/to_landing/unece/extract.py` | FE-110 |
| `ingestion/to_landing/uprp_statistics/__init__.py` | FE-111 |
| `ingestion/to_landing/ure_prices/__init__.py` | FE-112 |
| `ingestion/to_landing/uzp_bzp/__init__.py` | FE-113 |
| `ingestion/to_landing/uzp_bzp/extract.py` | FE-113 |
| `ingestion/to_landing/wikidata/__init__.py` | FE-114 |
| `ingestion/to_landing/wikidata/queries.rq` | FE-114 |
| `ingestion/to_landing/wikimedia_pageviews/__init__.py` | FE-115 |
| `ingestion/to_landing/wody_polskie_apgw/__init__.py` | FE-116 |
| `ingestion/to_landing/world_bank_gem/__init__.py` | FE-117 |
| `ingestion/to_landing/world_bank_gem/extract.py` | FE-117 |
| `ingestion/to_landing/world_bank_icp/__init__.py` | FE-118 |
| `ingestion/to_landing/world_bank_icp/extract.py` | FE-118 |
| `ingestion/to_landing/xbrl_filings/__init__.py` | FE-119 |
| `ingestion/to_landing/zus_psz/__init__.py` | FE-120 |
| `ingestion/to_landing/zus_yearbook/__init__.py` | FE-121 |
| `run.py` | FE-18, FE-26, FE-01 |
