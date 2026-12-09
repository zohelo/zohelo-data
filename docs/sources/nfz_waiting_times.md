# NFZ waiting times, API Terminy Leczenia (`nfz_waiting_times`)

**Built (register PLS-015, #2956).** NFZ publishes the waiting lists of contracted providers only through the API
Terminy Leczenia (v1.4 at `https://apinfz.nfz.gov.pl/app-itl-api-pcus/`; v1.3 at `api.nfz.gov.pl/app-itl-api` is
marked obsolete); there is no bulk file and the API keeps no history and gives no update time. Route:
`ingestion/to_landing/nfz_waiting_times/`, `/queues` for one case (1 stable, 2 urgent) and one NFZ voivodeship
branch (01-16) at a time, 25 records a page, one request at a time with a 0.3 s pause (the terms allow 10 a second
per IP), bounded retries. The site runs bot protection; a challenge or HTTP 403 fails the run and is never worked
around. Entity = one case × branch in one snapshot month (`queues_<YYYYMM>_case<c>_<pp>`, 32 a month), all pages
landed as one ZIP of the exact answers; version = time the read started; restart unit: one entity. A month is read
whole on the 20th (about 2.5 hours, about 6,000 pages); a second slot on the 27th (a week later: at most one scheduled run per week, owner decision of 25 Nov) reads only the entities of the
month still missing.

**Layers.** Bronze `bronze.nfz_waiting_times_queues`: one row per queue record, values as text. Silver
`silver.nfz_waiting_times_queues` (grain queue_id, the newest complete month: all 32 entities present, so a month cut
short is never shown half), `silver.nfz_waiting_times_providers` (entity table, grain branch × provider code) and
`silver.nfz_waiting_times_monthly` (counts per branch and Poland, case and month, accumulating one month per run).
Missing counts stay null and are not summed. Gold block `waiting_lists` (`gold_stage.build_nfz_waiting_times`, registered
in `warehouse/macros/sources/nfz_waiting_times.sql`), monthly, by NFZ branch (= voivodeship, NFZ code n = TERYT 2n)
and Poland, per case: waiting lists listed in the snapshot month, persons awaiting at the end of the statistics month
summed over the lists, and the number of lists summed. **These are zohelo calculations.** A list shown at several
places (`many_places` Y) enters once when all its places give the same count and not at all when they differ. A
branch may list a place across the voivodeship border (8 of 148,144 queues in November 2026); the counts follow the
branch. Draft KPIs `waiting_list_persons`, `waiting_lists` (stable case).

Every published statistic of every queue entry is also in Gold by rule (section "Gold by rule" below).

Left out: the forecast time to the benefit (published text, and a forecast), the accessibility attributes in Gold
(kept in Silver), the history before the first scheduled run (the API offers none).

**Licence.** "Regulamin API Terminy Leczenia" on the statute page of the v1.4 API
(`swagger-ui/statute.html`, the same clauses as the v1.3 terms): the source must be given with the address
https://api.nfz.gov.pl/, "Niedozwolone jest modyfikowanie danych przez Usługobiorcę", 10 requests per second per IP;
no licence name and no clause on commercial reuse. Licence row `nfz_itl_api_terms`.

## Gold by rule

The source's rules for the per-block Gold load (`gold.observations`, D35; the shared design is
[gold-coverage.md](../gold-coverage.md)). One block, the Silver table `nfz_waiting_times_queues` (stage
`warehouse/entity/gold_nfz_waiting_times_build.sql`): every published statistic of every queue entry of the newest
complete snapshot. The curated `build_nfz_waiting_times` (monthly counts by voivodeship, zohelo calculations) stays the
KPI layer. `nfz_waiting_times_monthly` is wholly in that curated block, and `nfz_waiting_times_providers` is an entity
table whose counts are derived from the queue entries, so neither is a block of its own.

**Measure keys.** `nfz_waiting_times:nfz_waiting_times_queues:<unit>:<statistic>.case<1|2>@M`, one frequency (M):

| Statistic | Unit | Date |
|---|---|---|
| `awaiting`: persons awaiting at the end of the statistics month | persons | the statistics month |
| `removed`: persons removed from the list in the statistics month | persons | the statistics month |
| `average_period`: the provider's average waiting period of the statistics month | days | the statistics month |
| `computed_average_period`: NFZ's computed average waiting period | days | the month of `computed_update` |

Case 1 is stable, case 2 urgent. **Series:** each queue entry is its own series, breakdown
`{"benefit", "provider", "place", "queue"}` (benefit as published, NFZ provider code, the place's TERYT code, the
API's `queue_id`, which is Silver's grain); no series is a total. A list shown at several places (`many_places` Y) is
one series per place, as the API publishes it: a sum over series counts such a list several times (Mazowieckie,
stable case, October 2026: 816,982 summed over entries against 569,623 in the curated count, which enters each list
once). Nothing is summed or deduplicated here.

**Geography.** The NFZ branch that lists the queue (= voivodeship) through the static rows of
`macros/sources/nfz_waiting_times.sql` (NFZ code n = TERYT 2n), as in the curated counts; the place's own TERYT code
is in the breakdown.

**Cells that are not plain observed values.** Not loaded, never 0: a statistic the API does not publish (null; 12,740
of 148,143 entries of November 2026 have no statistics); a value without a month; an `average_period` of 0 in a
month that removed nobody (`removed` 0: no one left the list, so the 0 is the API's placeholder, not a measured period;
62,393 entries). Published zeros of `awaiting` and `removed`, and an average of 0 days with persons removed (337), are
loaded as published. The forecast time to the benefit (`pcus`) is text and a forecast and is not loaded. Every
loaded row has status `ok`.

**Trial** (Dev run 46656799508, production Silver, snapshot November 2026): 343,816 rows, 343,816 series, 6 measures;
0 duplicates by series_key × date_key, 0 null keys, 0 rejected, coverage 100%, all 16 branches matched. Counts and
sums equal Silver per statistic (awaiting and removed 135,403 each, average_period 73,010). `computed_average_period`
has no value in production Silver (the API returned no computed data), so it has no rows yet. Statistics months
September (11,432 entries) and October 2026 (123,971). Largest stable-case list in Mazowieckie: ear, nose and throat
ward of provider 70001266, 20,544 persons awaiting at the end of October 2026, as in Silver.

