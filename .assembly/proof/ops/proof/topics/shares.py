"""Scenario check of TOPIC-001: topics are ranked by shares.

Written by the architect before the code. The two models run in memory over made-up headlines, articles and page views.
What the coder has to know:

topic_daily.sql, one row per topic and day as today; for each of three signals the share of the topic and how many times
its own usual share that is:
    share_news        matched headlines of the topic by weight (sum of weight in topic_matches) / all headlines of that
                      day in news_headlines (the Warsaw day of published_at, like day in topic_matches)
    share_volume      volume_share of topic_volume, which already is a share
    share_attention   views of the topic / views of all topics of that day in topic_attention
    usual share       over the days of the setting baseline_days before the day: sum of the topic / sum of all; for
                      volume the mean. The sum of the topic counts at least mad_floor, the mean at least
                      mad_floor / volume_per, so that a topic that was never named does not divide by 0.
                      Below min_baseline_days days with this signal there is no usual share.
    z_news, z_volume, z_attention   share / usual share: 1 is the usual level, 3 is three times as much; null without
                      one of the two. They keep their names, because publishing reads them.
    heat              the mean of the three by the setting weights; a missing signal drops out, as today. It is 1 at the
                      usual level. release is no longer added, it stays as a column only.
    news, volume and attention stay as they are. A day without any headline at all has no share_news.
topic_rank.sql: score is the mean heat over the days of the window, in the year too (without the share of hot days), so
it says how many times its usual level a topic had. trend compares it with the window before, as today.
The KPIs of a release come from ref('bridge_release_kpi') (release_id, kpi_key) with the day from ref('releases')
(release_id, release_date) and no longer from the column kpi_keys of releases; the list release_calendar stays as the
fallback by hand, as today.
docs/topics.md: the part "Heat score" says the same, with the words "share" and "usual"; "z-score" is no longer in it.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
import re
from typing import Any

import pyarrow as pa

from ops.proof.cases import Cases
from ops.proof.topic_models import Topics

ROOT = Path(__file__).resolve().parents[3]
FOLDER = "warehouse/models/gold/topics"
PROVES = [f"{FOLDER}/topic_daily.sql", f"{FOLDER}/topic_rank.sql", "docs/topics.md"]
TODAY = date(2026, 12, 27)
PERIODS = ["day", "week", "month", "quarter", "year"]
TEXT = pa.string()
Day = Callable[[int], int]


def topics(
    of: Day, every: Day, days: int = 120, release: int | None = None, views: int = 100, articles: float = 0.001
) -> Topics:
    """prices has of(n) of every(n) headlines n days ago; wages has 1 percent more or less. release: the days until a
    release of the KPI of prices. views, articles: those of prices today; before they are always 100 and 0.001."""
    held = Topics(str(TODAY))
    held.put("topic", [{"topic_key": key, "status": "active"} for key in ("prices", "wages")])
    headlines, matches = [], []
    for ago in range(days + 1):
        day = TODAY - timedelta(days=ago)
        noon = datetime(day.year, day.month, day.day, 11, tzinfo=UTC)
        for number in range(every(ago)):
            key = f"{ago}-{number}"
            headlines.append({"headline_id": key, "published_at": noon, "first_seen_at": noon, "outlet_key": "x"})
            if number < of(ago):
                matches.append({"headline_id": key, "topic_key": "prices", "day": day, "weight": 1.0})
    held.put("news_headlines", headlines)
    held.put("topic_matches", matches)
    past = [(ago, TODAY - timedelta(days=ago)) for ago in range(days + 1)]
    both = ("prices", "wages")
    held.put(
        "topic_volume",
        [
            {"topic_key": key, "day": day, "tone": 0.0}
            | {"volume_share": articles if key == "prices" and not ago else 0.001}
            for ago, day in past
            for key in both
        ],
    )
    held.put(
        "topic_attention",
        [
            {"topic_key": key, "day": day, "views": views if key == "prices" and not ago else 100}
            for ago, day in past
            for key in both
        ],
    )
    held.put("release_calendar", pa.schema([("kpi_key", TEXT), ("release_at", TEXT)]).empty_table())
    held.put("kpi_v2_map", pa.schema([("concept_key", TEXT), ("v2_key", TEXT)]).empty_table())
    held.put("topic_kpi", [{"topic_key": "prices", "kpi_key": "cpi_annual_rate", "role": "main"}])
    # the old column names no KPI, so only the new table brings the release
    day = TODAY + timedelta(days=release if release is not None else 300)
    held.put("releases", [{"release_id": "r1", "release_date": day, "kpi_keys": ""}])
    held.put("bridge_release_kpi", [{"release_id": "r1", "kpi_key": "cpi_annual_rate"}])
    return held


def daily(held: Topics, columns: str, ago: int = 0) -> tuple[Any, ...]:
    """These columns of prices on one day, rounded."""
    held.build("topic_daily")
    day = TODAY - timedelta(days=ago)
    row = held.rows(f"select {columns} from topic_daily where topic_key = 'prices' and day = date '{day}'")[0]
    return tuple(round(value, 3) if isinstance(value, float) else value for value in row)


def main() -> int:
    """All scenarios of TOPIC-001."""
    cases = Cases()
    one, two, three, four = (f"S-TOPIC-001-{n}" for n in range(1, 5))

    def equal_days() -> str:
        # yesterday 5 of 100, today 10 of 200, always 5 percent before
        held = topics(lambda ago: 10 if ago == 0 else 5, lambda ago: 200 if ago == 0 else 100)
        today, before = (daily(held, "share_news, heat", ago) for ago in (0, 1))
        return "same share, same heat" if today == before == (0.05, 1.0) else f"{today}, {before}"

    cases.same(one, "5 of 100, 10 of 200", found=equal_days, expected="same share, same heat")
    cases.same(
        one,
        "three times the page views and articles of a usual day",
        found=lambda: daily(
            topics(lambda _: 5, lambda _: 100, views=300, articles=0.003), "share_attention, z_volume, z_attention"
        ),
        expected=(0.75, 3.0, 1.5),
    )

    def above() -> str:
        held = topics(lambda ago: 6 if ago == 0 else 2, lambda _: 100)
        share, times, whole = daily(held, "share_news, z_news, heat")
        held.build("topic_rank")
        trend, score = held.rows("select trend, score from topic_rank where period = 'day'")[0]
        # 3 times by headlines (0.5), 1 by articles (0.3) and page views (0.2)
        right = (share, times, whole, round(score, 3)) == (0.06, 3.0, 2.0, 2.0)
        return f"above, trend {trend}" if right else f"{share}, {times}, {whole}, {score}, {trend}"

    cases.same(two, "2 then 6 percent", found=above, expected="above, trend up")
    cases.same(
        two,
        "a topic that was never named before",
        found=lambda: daily(topics(lambda ago: 6 if ago == 0 else 0, lambda _: 100), "z_news"),
        expected=(540.0,),
    )
    cases.same(
        two,
        "no usual level after 5 days",
        found=lambda: daily(topics(lambda _: 2, lambda ago: 100 if ago < 6 else 0), "z_news, heat"),
        expected=(None, 1.0),
    )

    def ranks() -> str:
        held = topics(lambda _: 5, lambda _: 100, days=460)
        held.build("topic_daily", "topic_rank")
        found = held.rows("select period, round(score, 3) from topic_rank where rank = 1 order by period")
        return str(len(found)) if found == [(period, 1.0) for period in sorted(PERIODS)] else f"{found}"

    cases.same(three, "periods", found=ranks, expected="5")

    def link() -> str:
        held = topics(lambda _: 5, lambda _: 100, release=0)
        found = daily(held, "release, heat")
        text = re.sub(r"\{#.*?#\}|--[^\n]*", "", (ROOT / FOLDER / "topic_daily.sql").read_text("utf-8"), flags=re.S)
        old = "kpi_keys" in text
        right = found == (1.0, 1.0) and "bridge_release_kpi" in held.asked["topic_daily"] and not old
        return "gold.bridge_release_kpi" if right else f"{found}, the old column is read: {old}"

    cases.same(four, "the release link", found=link, expected="gold.bridge_release_kpi")
    cases.same(
        four,
        "the day before a release",
        found=lambda: daily(topics(lambda _: 5, lambda _: 100, release=1), "release, heat"),
        expected=(0.5, 1.0),
    )

    def explained() -> list[bool]:
        whole = (ROOT / "docs/topics.md").read_text("utf-8")
        part = whole.split("## Heat score", 1)[1].split("\n## ", 1)[0].lower()
        return [word in part for word in ("share", "usual", "z-score")]

    cases.same(two, "docs/topics.md says how", found=explained, expected=[True, True, False])
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
