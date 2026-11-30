# Centrum e-Zdrowia open data (`cez_open_data`)

**Built (30 Nov 2026, registers PLS-036 and PLS-037, #3436, #3437).** Centrum e-Zdrowia (CeZ, dane.gov.pl institution
51) publishes its statistics as CSV resources of dane.gov.pl datasets; every dataset record states the licence
"CC0 1.0". The e-zdrowie Power BI dashboards (PLS-016) are not used. One source for the two register entries, because
they share the route, the producer and the file shape.

Route (`ingestion/to_landing/cez_open_data/`): the public API lists each dataset's resources
(`https://api.dane.gov.pl/1.4/datasets/<id>/resources`, no key, one request at a time, 3 s apart). A resource belongs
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

Bronze `bronze.cez_open_data_rows` (`ingestion/to_bronze/cez_open_data/load.py`): one row per data row, fields as
published text in `col_1` ... `col_7` in the order of the entity's layout. The column names must be exactly the
entity's layout (LAYOUTS in the loader); a row of another width, another layout or an empty file rejects the file into
`bronze.cez_open_data_rejected_files`. UTF-8, else Windows-1250 (the staff and ATC files); the ATC file opens with a
title line and an empty line. Older resources used other column names (for example `teryt` and
`liczba_osob_zaszczepionych_w_aptekach` until February 2023, with zero rows); only the newest file is loaded.

Silver: `silver.cez_vaccinations` (COVID-19, influenza, staff table) and `silver.cez_prescriptions` (voivodeship and
ATC files), one row per published value, names as published. `<5` is the publisher's suppression of a count from 1 to
4: `value_status = suppressed_lt5`, no value, never 0. A staff-table year not over at the file's Last-Modified (2023)
is `partial_year`. Tests: the grain of each model, closed lists, every Bronze entity yields Silver rows, and per model
the entities, the code shapes (4-digit powiat code, 3-character ATC code), the 16 voivodeships of every prescription
month and one file per entity.

Gold (`poc_build_cez_open_data`, registered in `warehouse/macros/sources/cez_open_data.sql`): block `vaccinations`
(COVID-19 persons by powiat and day, influenza persons by voivodeship and day, both frequency D; vaccinations and staff
by staff type x provider type, Poland, A, 2020 to 2022) and block `prescriptions` (by voivodeship and month with the
status as breakdown; by ATC code and month, Poland; both M). Geography from TERYT through `geo`: powiat code → powiat,
voivodeship name in capitals → voivodeship. Not loaded: `<5` cells, the partial year 2023, prescriptions without a
voivodeship (`_BRAK_DANYCH`). No total is derived: with suppressed cells the published parts do not add up to one.
KPIs `pharmacy_covid_vaccinated_persons` and `pharmacist_prescriptions`, draft, v2 map rows `needs-block` (no
publishable total or metrics model yet).

Left out: the older resources of each series (contained in the newest), PLS-038 (the frozen COVID-19 archive of all
settings), PLS-039 (weekly ARI consultation rates), PLS-040 (MZ-06 and MZ-11 tables) and the other CeZ datasets.

TRIAL_TEXT

Licence: `cc0_cez_open_data`, open. Dataset records 2592, 3010, 3021 and 3248 on dane.gov.pl state license_name
"CC0 1.0" (read through the API in Dev probe 46403991867, 30 Nov 2026). Attribution given anyway: "Źródło: Centrum
e-Zdrowia, dane.gov.pl".
