# Topics: what is being talked about, next to what the data says

Owner decision O32 (10 November 2026). The platform tracks what the news and the public are talking about and
ranks topics as hot for the day, week, month, quarter and year. Each topic is linked to the KPIs that measure it,
so the portals can show "what is being said, and what the data says" and put hot topics first. The data layer
(Bronze → Silver → Gold → published) is unchanged; topics are a second kind of input, attention signals, processed
the same way.

## Principles

- **Rules, not a model, decide the ranking.** Matching headlines to topics uses keyword dictionaries; the heat
  score is a documented formula. A language model may later suggest dictionary entries or classify headlines the
  rules miss, but it never writes text that is published and never changes a score directly.
- **Links, not content.** From news sites we keep the headline, link, outlet, language and publication time. Never the
  article text, its description or an image: each feed is reduced to those fields before it is landed (`reduce:
  news_feed`, owner decision of 10 Nov), so no copy with more is stored, not even in the Archive. Headlines are shown
  with the outlet's name and link to the article (the press publishers' right of EU directive 2019/790 art. 15, in
  Polish law since the 2024 copyright amendment, covers more than very short extracts; a headline with a link stays
  within it). Only feeds the outlet publishes for syndication (RSS/Atom) are read; robots.txt and each feed's terms
  are recorded in the register entry.
- **A topic does not need data.** "Cła USA" can be hot before any KPI measures it; the portal then shows the
  headlines and says that no indicator is linked yet.
- **Internal first.** Rankings run for at least two weeks without being shown; the owner reviews them, then the
  portals show them (zohelo.com publicly, bi.zohelo.com behind sign-in).

## Sources (register family J, all `current: true`)

| Signal | Source | What we keep | Refresh |
|---|---|---|---|
| Official releases | Release calendars of GUS, Eurostat (euro indicators), NBP (MPC meetings, publications), Ministry of Finance, ECB; the existing seed `release_calendar.csv` stays as the manual fallback | date, source, title, link, linked KPIs | daily |
| News headlines | RSS/Atom feeds of Polish business and general news: at the start Bankier.pl, Money.pl, Business Insider Polska, Rzeczpospolita (ekonomia), Puls Biznesu, Forsal, PAP (free feed), Notes from Poland (EN); more by register entry | title, link, outlet, language, published_at, feed | fetched twice a day, loaded weekly (O46) |
| News volume | GDELT 2.0 DOC API (CD-030): per topic query, daily article volume and tone in Polish-language and Poland-located coverage | topic, day, volume, normalised volume, tone | daily |
| Public attention | Wikimedia pageviews REST API (CD-025): daily views of the Polish (and English) Wikipedia articles listed per topic | article, day, views | daily |

As built (routes and terms in `docs/sources/<source_system>.md`): `news_feeds` (TP-001…TP-008, one register entry per
outlet; PAP parked, its feed is behind bot protection), a Landing fetch twice a day (05:05 and 17:05 UTC; the feeds keep
20 hours to 6 days) and a full dataflow on Saturday 17:35 UTC that loads the week's copies, before the weekly
platform build (Sunday 09:41 UTC) rebuilds the topics (O46; was a full dataflow every 3 hours); `wikimedia_pageviews`
(CD-025, Saturday 04:10 UTC) and `gdelt`
(CD-030, Saturday 04:30 UTC, each file covers the last 14 days, best effort: GDELT refuses shared runner addresses for long stretches), both built from the seed
`topic_signal.csv`, early so the day starts with yesterday's complete attention data; `release_calendars` (Eurostat
euro indicators, GUS kalendarium, ECB; TP-010, TP-011, TP-014; 05:00 UTC, before the day's releases). NBP and
the Ministry of Finance calendars are parked (TP-012, TP-013: bot protection, refused connections).

**Storage.** Landing keeps exact source bytes (docs/landing.md), so a feed copy still holds the outlet's
description snippets; Bronze and every later layer keep only title, link, outlet, language and time. The raw
copies are moved to the Archive and, because Bronze holds them, archive retention keeps them (about 1 GB a year
compressed). Deleting raw copies once Bronze holds them is a retention change beyond the current policy and
waits for the owner.

Not now: Google Trends (no general public API), X/Reddit/TikTok APIs (paid or restricted; CD-017…024 stay
registered), PAP Biznes paid services (CD-008).

## Topics and their links (seeds)

| Seed | Columns |
|---|---|
| `topic.csv` | topic_key, name_pl, name_en, description_pl, description_en, parent_key, sort, status (draft/active) |
| `topic_kpi.csv` | topic_key, kpi_key (v2 key), role (`main` = the KPI that answers the topic, `related`) |
| `topic_keyword.csv` | topic_key, lang, pattern (case-insensitive, matched on word stems: `inflacj`, `drożyzn`, `stóp procentow`), weight, exclude (patterns that cancel a match) |
| `topic_signal.csv` | topic_key, signal (`gdelt_query`, `wiki_article`), value (the GDELT query; the Wikipedia article title with language) |
| `release_kpi.csv` | publisher, pattern (on the release title), kpi_key: links official releases to v2 KPIs (Eurostat also by dataset code) |

Patterns are RE2 regular expressions on the lower-case title, anchored at a word start
(`(^|[^\pL\pN])(pattern)`), so a stem matches every inflected form (`inflacj`, `st[oó]p\pL* procentow`); a
pattern may end in `([^\pL]|$)` to match a whole word (`płac(a|y|e)([^\pL]|$)` keeps `płacić` out). Keywords
of a language match only headlines in that language. `tests/topic_seeds.sql` compiles every pattern.

The first set covers the zohelo-bi slice and the themes Polish economic news returns to: inflation and prices,
interest rates and the NBP, wages, labour market, unemployment, the złoty, GDP and growth, public finances and
debt, housing and mortgages, energy prices, demography and migration, EU funds (KPO), trade and tariffs, industry,
retail sales, consumer and business sentiment, regional economy. About 30 topics, each with at least one main KPI
where the platform has one.

## Matching

A headline matches a topic when one of the topic's patterns occurs and none of its exclusions does. A headline can
match several topics. Each match keeps the pattern that hit, so a wrong match can be traced to a dictionary line.
Unmatched headlines are kept (for dictionary work) and counted in `gold.topic_quality`.

## Heat score

A topic is hot when it takes a larger share of the news and of the attention than it usually does. A day with more news
makes no topic hotter. For each topic and day *d* three signals are turned into shares:

- `share_news` = headlines matched on *d*, weighted by pattern weight, of all headlines of *d*,
- `share_volume` = matching articles of all articles that GDELT watched on *d*,
- `share_attention` = Wikipedia views of the topic's articles on *d*, of the views of all topics' articles.

The usual share of a signal is the one of the 90 days before *d* (`baseline_days`): the sum of the topic divided by the
sum of all, for `share_volume` the mean. The sum of the topic counts at least `mad_floor`, the mean at least `mad_floor`
divided by `volume_per`, so a topic that was never named does not divide by 0. With fewer than 7 days that have the
signal (`min_baseline_days`) there is no usual share. News counts 0 on days the feeds ran without a match; a day without
any headline has no share.

`z_news`, `z_volume` and `z_attention` are the share divided by the usual share: 1 is the usual level, 3 is three times
as much. The columns keep the names they had, because publishing reads them.

`heat(d) = 0.5·z_news + 0.3·z_volume + 0.2·z_attention`, where a missing signal drops out and the weights of the others
are rescaled. Heat 1 is the usual level. The day of an official release adds nothing; it stays as the column `release`.
Weights live in `warehouse.yaml` (`topics:` block), not in code; `warehouse/build.py` passes the block to every build as
the dbt var `topics`. The days are Warsaw days. Release days come from `silver.releases` with the KPIs of
`gold.bridge_release_kpi`, and from the seed `release_calendar.csv`. `gold.topic_daily` keeps 455 days (the year window
plus its baseline).

Ranking per period, on the day of the run:

| Period | Window | Score |
|---|---|---|
| day | today | heat(today) |
| week | last 7 days | mean heat |
| month | last 30 days | mean heat |
| quarter | last 91 days | mean heat |
| year | last 365 days | mean heat |

The score says how many times its usual level a topic had. A topic enters a period's list only with at least 3 matched
headlines in the window (day: 2). Ties are broken by headline count. The trend arrow compares the window with the window
before it.

## Models

Bronze `bronze.news_items`, `bronze.gdelt_timeline`, `bronze.wiki_pageviews`, `bronze.release_calendar_items` →
Silver `silver.news_headlines` (deduplicated by canonical URL, then by outlet + normalised title),
`silver.gdelt_daily` and `silver.wiki_article_views` (the timelines per query and the views per article, as
published), `silver.topic_volume` and `silver.topic_attention` (built on them per topic), `silver.releases` → Gold
`gold.topic_matches`,
`gold.topic_daily` (topic × day: signals, shares, heat), `gold.topic_rank` (period × rank), `gold.topic_quality`
(feed freshness, matched share, topics without signals). Headlines are kept for 400 days, then dropped (enough for
the year ranking); scores are kept.

## Published

`06_published/v2/topics.json`, contract in [published.md](published.md) ("topics.json").

**Internal review.** While `topics.publish` is false, `gold.publish` writes the same document to
`06_published/v1/review/topics.json` (served by the data portal after sign-in at
`/api/published/v1/review/topics.json`) and a review table (top topics per period with their first headline and
the shares behind the heat) to the job summary of the run, so each evening's Pipeline run page shows the day's
ranking; run pages keep the history of the review period. Switching `topics.publish` to true (owner, after at
least two weeks) writes `06_published/v2/topics.json` instead; the review copy then stays as written last and is
removed with v1.

## Quality checks (the run fails, or warns, as stated)

- every active feed delivered items in the last 48 hours (warn), none for 7 days (fail and alert),
- matched share of headlines between 10% and 90% (warn outside),
- every active topic has at least one signal configured (fail),
- `topics.json` within its size limit and schema (fail).

As built: `gold.topic_quality` (one row per check and subject, status ok / warn / fail);
`tests/topic_quality.sql` fails the build on a fail row, `tests/topic_quality_warn.sql` warns; GDELT or Wikipedia
days older than 3 days per topic are warnings (`volume_stale`, `attention_stale`); `unmatched_headlines` counts the
last 7 days' headlines no topic matched (dictionary work); `gold.publish` checks size and schema.
