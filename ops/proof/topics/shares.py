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

from ops.proof.cases import Cases
from ops.proof.worlds.topics_shares import daily, topics

PROVES = ["{FOLDER}/topic_daily.sql", "{FOLDER}/topic_rank.sql", "docs/topics.md"]


def main() -> int:
    """All scenarios of TOPIC-001."""
    cases = Cases()
    one = "S-TOPIC-001-1"
    two = "S-TOPIC-001-2"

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

    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
