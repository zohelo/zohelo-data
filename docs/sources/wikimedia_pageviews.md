# Wikimedia pageviews (`wikimedia_pageviews`, topics)

**Implemented (10 Nov 2026, register CD-025; topics layer O32).** Per `wiki_article` row of `topic_signal.csv`
(`<lang>:<Title>`), daily user views from the pageviews REST API
(`https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/<lang>.wikipedia.org/all-access/user/<Title>/daily/<start>/<end>`),
455 days on the first landing, 14 days afterwards, 0.2 s apart, with the platform's user agent (Wikimedia's
User-Agent policy). A 404 (renamed article) is a warning. Bronze `bronze.wiki_pageviews` (accumulating), Silver
`silver.wiki_article_views` (the newest copy of each article and day, as published) and `silver.topic_attention`
(views summed over a topic's articles per day). Pageview data: CC0 1.0.

## Gold by rule

The source's rules for the per-block Gold load (`gold.observations`, D35; the shared design is
[gold-coverage.md](../gold-coverage.md)); stage `warehouse/entity/gold_wikimedia_pageviews_build.sql`, one block, the
Silver table `wiki_article_views` (one row per article and day, as published). No `poc_build` stage and no KPI: an
attention signal is not a statistic of the curated facts; the topic sums and the heat score stay in the topics layer
(`gold.topic_daily`).

**Measure key.** `wikimedia_pageviews:wiki_article_views:page_views:user@D`, daily views by users (agent `user`, all
access; the only series the API is asked for), unit `page_views`, frequency D, `date_key` the day. Breakdown
`{"project", "article"}`: the Wikipedia (`pl.wikipedia`, `en.wikipedia`) and the title as the API returns it (the label
with spaces). No total over articles (`is_total` false): the topic sums of `silver.topic_attention` are the topics
layer's own calculation, not a published figure. Geography none (`_Z`): pageviews are counted worldwide, not by area.

**Cells.** Views as published; a published 0 is kept (the API lists days with no view as 0); a day the API does not
list has no row; nothing is 0-filled.

Dev trial 47756146264 (7 Dec 2026, final code, read-only against production Bronze): 52,184 Bronze rows in 1,333 files, 79
entities = 79 articles; Silver `wiki_article_views` 36,950 rows, 2025-08-12 to 2026-12-04 (480 days; 11 articles have
fewer days), 1,358 published zeros; `topic_attention` equal to main's SQL on the same Bronze (16,800 rows, 0 differ).
Gold: 1 block, result `complete`, 36,950 rows (= Silver), 79 series, 1 measure, 0 duplicates by series_key x date_key,
all `_Z`, views 0 to 44,339 (14 series hold zeros, most `pl:Wynagrodzenie`, 235 days). pl:Inflacja 28 Nov to 4 Dec:
17, 35, 49, 49, 39, 72, 41; the most viewed article over the window is en:Gross_domestic_product (1,482,017).
