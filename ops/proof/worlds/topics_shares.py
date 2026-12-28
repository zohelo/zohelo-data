"""What the checks of TOPIC-001 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pyarrow as pa

from ops.proof.topic_models import Topics

ROOT = Path(__file__).resolve().parents[3]
FOLDER = "warehouse/models/gold/topics"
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
