"""Scenario check of TOPIC-004: topics are ranked by shares.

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

import re

from ops.proof.cases import Cases
from ops.proof.worlds.topics_shares import FOLDER, ROOT, daily, topics

PROVES = ["{FOLDER}/topic_daily.sql", "{FOLDER}/topic_rank.sql", "docs/topics.md"]


def main() -> int:
    """All scenarios of TOPIC-004."""
    cases = Cases()
    four = "S-TOPIC-004-4"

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

    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
