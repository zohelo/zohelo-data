# Centrum e-Zdrowia open data (`cez_open_data`)

**Built (30 Nov 2026, registers PLS-036 and PLS-037, #3436, #3437; PLS-038 added 1 Dec 2026, #3478).** Centrum e-Zdrowia (CeZ, dane.gov.pl institution
51) publishes its statistics as CSV resources of dane.gov.pl datasets; every dataset record states the licence
"CC0 1.0". The e-zdrowie Power BI dashboards (PLS-016) are not used. One source for the three register entries, because
they share the route, the producer and the file shape.

Route (`ingestion/to_landing/cez_open_data/`): the public API lists each dataset's resources
(`https://api.dane.gov.pl/1.4/datasets/<id>/resources`, no key, one request at a time, 3 s apart), in id order
(`sort=id`: unsorted, the pages of a dataset of more than 100 resources repeat some and skip others, Dev probe
46574431613); fewer distinct resources than the listing's count fails Landing. A resource belongs
to an entity by its dataset and title; its file is the resource with the newest `data_date`. Each newest file is
cumulative (the whole history of its series), so older resources are not landed. Two files with the same newest date
fail Landing; a resource without a file is listed, not landed. Version = Last-Modified; a file is downloaded only when
its URL is not landed yet (each upload is a new dated path). Restart unit: one file. Monthly run on the 21st.

| entity | dataset | what | period | updates |
|---|---|---|---|---|
| `covid_powiat_daily` | 2592 | persons vaccinated against COVID-19 in pharmacies, by powiat (TERYT code) and day | 2021-07-01 on | new cumulative file about monthly |
| `flu_voivodeship_daily` | 3010 | persons vaccinated against influenza in pharmacies, by voivodeship and day | 2022-09-01 to 2023-06-04 | frozen |
| `vaccination_staff_annual` | 3021 | COVID-19 and influenza vaccinations and the staff who gave them, by staff type and provider type (pharmacy or other), Poland | 2020 to 2023 (2023 to 26 March) | frozen |
| `rx_voivodeship_monthly` | 3248 | pharmaceutical prescriptions issued in pharmacies, by voivodeship, month and fulfilment status | 2020-04 on | new cumulative file about monthly |
| `rx_atc_monthly` | 3248 | the same by ATC code (3 characters) and month, Poland | 2022-01 to 2023-05 | frozen |
| `covid_powiat_archive` | 2477 | ZIP of the daily COVID-19 reports by powiat (TERYT `t` + code): cases, cases per 10,000, deaths (with and without comorbidities), primary-care test orders, recoveries, quarantine, tests by result | report days 24 Nov 2020 to 16 Sep 2021 (297 CSV) | frozen |
| `covid_voivodeship_archive` | 2477 | the same by voivodeship | the same | frozen |
| `covid_national_history` | 2477 | daily national figures: new and cumulative cases, deaths, recoveries, active cases, quarantine, surveillance | 3 Mar to 23 Nov 2020 | frozen |
| `vaccination_gmina_coverage` | 2476 | residents vaccinated with a first dose and fully per gmina, by age band, with the population and the two shares | one day, 29 Mar 2022 (the newest of 235 daily files) | frozen |

Bronze `bronze.cez_open_data_rows` (`ingestion/to_bronze/cez_open_data/load.py`): one row per data row, fields as
published text in `col_1` ... `col_7` in the order of the entity's layout. The column names must be exactly the
entity's layout (LAYOUTS in the loader); a row of another width, another layout or an empty file rejects the file into
`bronze.cez_open_data_rejected_files`. UTF-8, else Windows-1250 (the staff and ATC files); the ATC file opens with a
title line and an empty line. The four PLS-038 entities go to `bronze.cez_open_data_wide_rows` (up to 24 columns):
the archives hold one CSV per report day (`<yyyymmddhhmmss>_rap_<rcb|gov>_<pow|woj>_eksport.csv`, plus a `readme.txt`
that is not loaded), whose columns changed over time (powiat four layouts, voivodeship three: without the record date
in December 2020 and January 2021, without recoveries from 24 November 2020, and one `rap_gov` file of 7 January 2021
with cases and deaths only). A member must have exactly one of the entity's layouts; its fields go to the position of
the column name in the entity's canonical list, a column the layout lacks is NULL, and `member` keeps the member (or
file) name, which carries the report date. Older resources used other column names (for example `teryt` and
`liczba_osob_zaszczepionych_w_aptekach` until February 2023, with zero rows); only the newest file is loaded.

Silver: `silver.cez_vaccinations` (COVID-19, influenza, staff table) and `silver.cez_prescriptions` (voivodeship and
ATC files), one row per published value, names as published. `<5` is the publisher's suppression of a count from 1 to
4: `value_status = suppressed_lt5`, no value, never 0. A staff-table year not over at the file's Last-Modified (2023)
is `partial_year`. Tests: the grain of each model, closed lists, every Bronze entity yields Silver rows, and per model
the entities, the code shapes (4-digit powiat code, 3-character ATC code), the 16 voivodeships of every prescription
month and one file per entity. `silver.cez_covid_daily` (PLS-038): one row per entity, area and report day (the day
in the member name, the day the figures were published; `stan_rekordu_na`, the day before, is `record_date`), every
report figure typed; empty fields and fields a layout lacks are NULL, never 0, and a non-number would be counted in
`unparsed_cells` (0 in the trial). Its test requires 380 powiats and Poland on every powiat-archive day, 16
voivodeships and Poland on every voivodeship-archive day, no missing report day, and one file per entity.
`silver.cez_vaccination_coverage`: one row per gmina, measure and age band (17 values per gmina); TERYT codes that lost
their leading zero are padded; the file's names are doubly encoded (UTF-8 read as Windows-1250) and are not carried.

Gold (`poc_build_cez_open_data`, registered in `warehouse/macros/sources/cez_open_data.sql`): block `vaccinations`
(COVID-19 persons by powiat and day, influenza persons by voivodeship and day, both frequency D; vaccinations and staff
by staff type x provider type, Poland, A, 2020 to 2022) and block `prescriptions` (by voivodeship and month with the
status as breakdown; by ATC code and month, Poland; both M). Geography from TERYT through `geo`: powiat code → powiat,
voivodeship name in capitals → voivodeship. Block `covid` (PLS-038): COVID-19 cases and deaths by report day (D)
per powiat, per voivodeship and for Poland, the national history continuing the Poland series before 24 Nov 2020
(no overlap; the powiat archive's own Poland row, equal to the voivodeship archive's on every day, is not loaded);
vaccination coverage per gmina on 29 Mar 2022 (D): population, first-dose and fully vaccinated persons (all ages and
six age bands as breakdown), and the two shares in % of the population. A gmina is matched by its first six TERYT
digits, because the type digit changed for gminas that became urban-rural after 2022. The tests, quarantine and
recoveries stay in Silver. Not loaded: `<5` cells, the partial year 2023, prescriptions without a
voivodeship (`_BRAK_DANYCH`). No total is derived: with suppressed cells the published parts do not add up to one.
KPIs `pharmacy_covid_vaccinated_persons`, `pharmacist_prescriptions`, `covid_new_cases`, `covid_deaths` and
`covid_fully_vaccinated_share`, draft, v2 map rows `needs-block` (no
publishable total or metrics model yet).

Left out: the older resources of each series (contained in the newest), the "current data" files of dataset 2477
(the archives' last day), the older gmina coverage files, dataset 2538 (vaccinations report: a 651 MB record-level
CSV and two ZIPs) and 2582 (2.9 GB record-level files), PLS-039 (its own source, `cez_ari`), PLS-040 (MZ-06 and
MZ-11 tables) and the other CeZ datasets.

Dev trial 46516251593 (30 Nov 2026): 5 files, 9.8 MB, in 93 s, and a second run downloaded nothing; 213,758 Bronze
rows, 0 rejected, a second load appended nothing. Silver `cez_vaccinations` 210,444 rows (COVID-19 206,343, of which
120,867 are `<5`; influenza 3,937; staff table 164, of which 44 in the partial year 2023) and `cez_prescriptions`
3,437 rows (voivodeship file 2,043, of which 91 `<5`; ATC file 1,394, one empty ATC field in each of 17 months); 31
tests, 0 failures. Gold 92,801 rows, 8 measures, 525 series, 0 duplicates by series_key x date_key, every geography
code matched (360 powiat codes). Published zeros are kept (1,286 influenza voivodeship-days, 17 staff-table cells).
Values: Warszawa (powiat 1465) 708 persons vaccinated against COVID-19 in pharmacies on 30 Oct 2026; all powiats in
October 2026 113,348 in the published cells (3,616 powiat-days; `<5` cells not in it); dispensed pharmaceutical
prescriptions in September 2026 389,982 (16 voivodeships), mazowieckie 45,071; pharmacists in pharmacies gave
1,607,514 COVID-19 vaccinations in 2022.

PLS-038, Dev trial 46574697204 (1 Dec 2026, final code, all nine entities): 9 files, 19.0 MB, in 135 s, and a
second run downloaded nothing; Bronze 213,758 rows plus 120,949 wide rows (two archives of 297 report CSVs each, the
history and the gmina file), 0 rejected, a second load appended nothing. Silver `cez_covid_daily` 118,472 rows
(powiat archive 113,157, voivodeship archive 5,049, history 266), `stan_rekordu_na` is the day before the report day
on all 104,276 rows that have it, the Poland rows of the two archives agree on every day, empty fields 102 cases and
2,054 deaths (powiat) not loaded; `cez_vaccination_coverage` 42,109 rows (2,477 gminas, 608 codes padded); 59 tests
on the four models, 0 failures. Gold 369,088 rows (block covid 276,287), 0 duplicates by series_key x date_key,
every geography code matched (17 voivodeship and Poland codes, 380 powiats, 2,477 gminas, 72 of them by six digits).
Values: Poland's peak 35,251 cases reported on 1 Apr 2021 and 954 deaths on 8 Apr 2021, 75,454 deaths reported from
3 Mar 2020 to 16 Sep 2021; 470,300 cases in April 2021 (voivodeships 464,859, powiats 464,395: the parts are
published as they are); Warszawa (powiat 1465) 2,143 cases and 14 deaths reported on 26 Mar 2021; Warszawa (gmina
1465011) 1,363,587 residents fully vaccinated on 29 Mar 2022, 76.0 % of 1,794,166; shares per gmina 25.6 % to
79.5 %. Published zeros are kept (32,543 area-days with no case, 84,421 with no death).

Licence: `cc0_cez_open_data`, open. Dataset records 2592, 3010, 3021, 3248, 2476 and 2477 on dane.gov.pl state
license_name "CC0 1.0" (read through the API in Dev probe 46403991867, 30 Nov 2026). Attribution given anyway: "Źródło: Centrum
e-Zdrowia, dane.gov.pl".
