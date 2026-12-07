# GDELT DOC 2.0 API (`gdelt`, topics)

**Implemented (10 Nov 2026, register CD-030; topics layer O32).** Per `gdelt_query` row of the seed
`topic_signal.csv` (an English query with `sourcecountry:PL`; GDELT searches machine-translated coverage), two
small JSON timelines a day from `https://api.gdeltproject.org/api/v2/doc/doc`: `mode=timelinevolraw` (matching
articles per day and all monitored articles, `norm`) and `mode=timelinetone`; 3 months (the API's window) on the
first landing, 2 weeks afterwards. Files are built by `ingestion/to_landing/gdelt/` from the seed and landed
through the shared `bulk_file` pattern. GDELT allows one request every 5 seconds and refuses shared GitHub runner
addresses for long stretches (HTTP 429, Dev probes 42784542844, 42785760450: one of six queries answered after
back-off), so the daily run is best effort: 6 s between requests, a different first topic each day, stop after 3
refused files in a row or 40 minutes; stale topics show in `gold.topic_quality`. Bronze `bronze.gdelt_timeline`
(accumulating), Silver `silver.gdelt_daily` (the newest copy of each point, per query, mode and day, as published) and
`silver.topic_volume` (per topic and day; volume_share = volume / norm).
Terms: unrestricted use with a citation of the GDELT Project and a link (gdeltproject.org/about.html).

## Gold by rule

The source's rules for the per-block Gold load (`gold.observations`, D35; the shared design is
[gold-coverage.md](../gold-coverage.md)); stage `warehouse/entity/gold_gdelt_build.sql`, one block, the Silver table
`gdelt_daily` (one row per topic query, mode and day, as published). No `poc_build` stage and no KPI: an attention
signal is not a statistic of the curated facts; the topic signals and the heat score stay in the topics layer
(`gold.topic_daily`).

**Measure keys.** `gdelt:gdelt_daily:news_articles:volraw@D`, the articles matching the topic's query that day (mode
`timelinevolraw`, unit `news_articles`), and `gdelt:gdelt_daily:gdelt_tone:tone@D`, their average tone (mode
`timelinetone`, unit `gdelt_tone`, GDELT's score from -100 to +100); frequency D, `date_key` the day. Breakdown
`{"topic"}`, the topic of `topic_signal` whose query was asked (one query per topic); no total over topics (queries
overlap; `is_total` false). Geography: the query's `sourcecountry:` filter (a FIPS 10-4 code, Silver
`source_country`); `PL` is Poland, any other code or none stays `_X` with the code kept (Gold has no FIPS map). Every
query names `sourcecountry:PL`.

**Cells.** Values as published, published zeros of the article count kept. Not loaded: a point that is the newest
of its file (Silver `last_point_of_file`): the day was still being counted when the file was landed, and a later copy
of that day was higher in 4 of 5 cases while every earlier day, the day before included, repeated exactly (47
compared; Dev probes 47755797708, 47756928303); the next file replaces it and the day loads then. The `norm` of volraw points (all articles GDELT monitored that day: a total of
GDELT returned with every query, not a series of the topic, and two copies landed at different times can differ; Silver
keeps it, `topic_volume` uses it). A tone point unless the same topic and day has a loaded article count above 0:
GDELT prints tone 0 on a day the query matched no article (an average of no article is no value), and the volraw file
of a day often did not land (GDELT refuses runner addresses), so a tone needs positive evidence of articles. Text that is not a number fails `tests/gdelt_daily_complete.sql`; nothing is 0-filled. Only one
point a day is accepted (timestamp at midnight); a response with a finer timeline fails the Silver unique test.
`silver.topic_volume` (the heat score) still reads the newest point of each day, the partial one included; that is
the topics layer's choice and unchanged here.

Dev trial 47784755853 (7 Dec 2026, final code, read-only against production Bronze): 1,306 Bronze rows in 26 files,
18 entities of 13 topics (the other 22 topics have not landed yet: GDELT refuses runner addresses, the run is best
effort); every point at `T000000Z`, one point per file and day, no text that is not a number; Silver `gdelt_daily`
1,221 rows (volraw 680, tone 541; 18 newest points of their files, 13 of them 0), `topic_volume` equal to main's SQL
on the same Bronze (881 rows, 0 differ); norm differs between topics on 5 of 91 days. 230 volraw days with 0
articles, the tone on 121 of them 0.0; no tone of 0 on a day with articles; 201 tone points without a volraw point.
Gold: 1 block, result `complete`, 888 rows (volraw 670 = 680 less 10 newest points; tone 218 of 541: only tones on a
topic-day with a loaded count above 0), 15 series, 2 measures, 0 duplicates by series_key x date_key, all `PL`,
2026-08-13 to 2026-12-03. Zeros: 223 published zeros of the article count, 0 tones of 0. Article counts 0 to 94, tone
-6.31 to +5.11. (The first trial, 47756146264, loaded 95 tones of 0 from days without a volraw point; review of #3573.)
