# CEIDG entry counts (`ceidg`)

**Built (30 Nov 2026, register PLG-014, #3049).** CEIDG, the Central Register and Information on Economic Activity
(Centralna Ewidencja i Informacja o Działalności Gospodarczej), registers sole traders and the partners of civil-law
partnerships; the Ministry of Development and Technology serves it through the CEIDG and Biznes.gov.pl data
warehouse (https://dane.biznes.gov.pl/) to registered users. There is no bulk file.

Route (`ingestion/to_landing/ceidg/`): the API v3, `https://dane.biznes.gov.pl/api/ceidg/v3/firmy`, with the owner's
token (repository secret `SOURCE_CEIDG_API_TOKEN`, `Authorization: Bearer`; the v2 paths of the integrator guide
answer 404 since November 2026). `/firmy` returns a page of entries (`limit` 1-25) and `count`, the number of
matching entries. Filters used: `wojewodztwo` (the voivodeship's Polish name with diacritics, any case) and `status`
(AKTYWNY, WYKRESLONY, ZAWIESZONY, OCZEKUJE_NA_ROZPOCZECIE_DZIALANOSCI, WYLACZNIE_W_FORMIE_SPOLKI; none = all five, whose
counts add up to the total: 6,365,454 on 30 Nov 2026, Dev probe 46423647984). A filter value it does not know and a
filter nothing matches both answer HTTP 204 with no body; an unknown status answers an HTML page with HTTP 200. One
request per area x status: Poland and the 16 voivodeships x all statuses and the five, 102 requests with `limit=1`,
4 s apart (published limits 50 requests per 180 s and 1,000 an hour, optimal interval 3.6 s): 870 s in Dev trial
46425866207.

**Counts only.** Every answer also carries one entry: a sole trader's name, NIP, REGON and business address. The
extractor keeps `count` and drops the body before anything is written, so no entry reaches Landing, the Archive, a
Dev scratch prefix or the platform. The Landing file is one JSON document of the 102 reduced answers (area code,
status, HTTP status, count, query), not the exact bodies. Entity `counts`; version = the time the read started (the
API gives no data date); one copy per UTC day (a second run that day sends no request). Restart unit: the whole read;
a read that fails a guard (an answer without an integer `count`, HTTP 204 for an area total, another HTTP status after
the retries) lands nothing.

Bronze `bronze.ceidg_counts`: one row per answer of every read (each copy is a snapshot, so every copy is kept);
a document of another shape is rejected into `bronze.ceidg_rejected_files`. Silver `silver.ceidg_entry_counts`:
snapshot day x area (PL or the TERC voivodeship code) x status (`_T` = all); HTTP 204 for one status of an area is
`answer_status = 'no_match'`, entries 0. Gold block `entries` (`warehouse/macros/sources/ceidg.sql`): one measure per
status, `ceidg:entries:entries:<status>`, daily frequency on the read day, unit `entries` as published (D33);
no_match answers are not loaded. KPI `ceidg_active_entries` (draft): status AKTYWNY. Poland includes entries whose
business address has no voivodeship (abroad or not stated), so the voivodeships do not add up to it: 795,584 of
6,365,458 entries on 30 Nov 2026 (Dev trial 46425866207: active 2,641,970, struck off 2,776,658, suspended 843,898,
partnership-only 96,498, waiting to start 6,434; mazowieckie 887,854, lubuskie 144,077). A status breakdown can
differ from the area total by a few entries registered during the read (1 in two voivodeships in that trial).

Left out (same API): counts by PKD (the filter takes only full subclass codes such as `6201Z`, about 650 of them, and
one answer took 37 s), by powiat or gmina (filters by name, which are not unique), new registrations by start date
(`dataod`/`datado` filter the start date; some entries carry start dates decades ahead), and the entries themselves.
Schedule: monthly, on the 1st at 05:35 UTC (the warehouse is updated daily; the counts move slowly).

Licence: unresolved. The warehouse states no reuse terms for its data ("Aby skorzystać z Hurtowni danych CEIDG i
Biznes.gov.pl musisz posiadać konto"; the footer's "należą do informacji publicznych i udostępniamy je bezpłatnie"
covers the site's articles), so the source is built and stays internal (`licence_key` `unresolved`).
