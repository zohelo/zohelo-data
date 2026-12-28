"""Rules about the short news about a KPI.

Moved here from ops/repo_check.py by DOCS-002.
Holds, unchanged: period_ordinal, brief_change, brief_extreme, PP_UNITS, DIFF_UNITS, brief_change_unit, _utc,
briefs_problems.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta


def period_ordinal(period: str) -> int:
    """A v2 period as a number that grows by one per period of its frequency ('2025' → 2025, '2025-Q3' → 8102,
    '2025-09' → 24308)."""
    year = int(period[:4])
    if len(period) == 4:
        return year
    if period[5] == "Q":
        return year * 4 + int(period[6]) - 1
    return year * 12 + int(period[5:7]) - 1


def brief_change(value: float, before: float | None, change_unit: str) -> float | None:
    """The change of a brief against an earlier value: the difference for `pp` and `diff`, the relative change in %
    for `%` (None when the earlier value is not above zero); rounded to 6 decimals; None without an earlier value."""
    if before is None:
        return None
    if change_unit in ("pp", "diff"):
        return round(value - before, 6)
    if before <= 0:
        return None
    return round((value - before) / before * 100, 6)


def brief_extreme(periods: list[str], values: list[float | None], at: int, min_periods: int) -> dict | None:
    """Whether values[at] is the highest or lowest for at least ``min_periods`` observed values back: walking back
    from ``at``, every observed value is below it (highest) or above it (lowest) until ``since_period``, the last
    period with a value as high (as low) or more; ``since_period`` is None when no earlier value reaches it (a record
    over the whole series). ``periods`` counts the observed values passed. None when neither holds."""
    value = values[at]
    earlier = [(periods[i], values[i]) for i in range(at - 1, -1, -1) if values[i] is not None]
    for kind, beaten in (("highest", lambda v: v < value), ("lowest", lambda v: v > value)):
        count = 0
        since = None
        for period, v in earlier:
            if not beaten(v):
                since = period
                break
            count += 1
        if count >= min_periods:
            return {"kind": kind, "since_period": since, "periods": count}
    return None


PP_UNITS = ("index_py_100", "index_pp_100")  # 100 + a rate in %: the difference is in percentage points

DIFF_UNITS = ("gini_0_100", "balance")  # points on a bounded scale or a balance: a relative change means nothing


def brief_change_unit(aggregation: str, unit_key: str, values: list[float | None]) -> str:
    """How a brief states a change (docs/published.md, briefs.json): `pp` (the difference, in percentage points)
    for KPIs with aggregation `rate`, units in % (`pct…`) and the indices against the previous year or period;
    `diff` (the difference, in the value's own unit) for the Gini scale, balances and every series with a negative
    value (signed sums such as current-account or FDI balances in mln EUR); `%` (the relative change) for the
    other levels (counts, money, index levels, ratios). ``values`` are the series' values."""
    if aggregation == "rate" or unit_key.startswith("pct") or unit_key in PP_UNITS:
        return "pp"
    if unit_key in DIFF_UNITS or any(v is not None and v < 0 for v in values):
        return "diff"
    return "%"


def _utc(stamp: str) -> datetime:
    return datetime.strptime(stamp[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC)


def briefs_problems(
    briefs: dict, kpis: dict[str, dict], series: dict[str, dict], latest: dict, calendar: dict
) -> list[str]:
    """Cross-file rules of briefs.json: each brief is one latest.json value (same source, unit, period, value,
    previous and year-ago value, flags), of a geography the file allows, at most once per KPI and geography;
    year_ago_period and year_ago_value are both set or both null, the year-ago value is the series' value of that
    period; changes, the change unit and the extreme are what the numbers give (brief_change, brief_change_unit,
    brief_extreme on the series of series.json); detected_at is at most window_days before generated_at and has its
    entry in detections (also within the window, one per KPI, geography and period); `detected` release dates are
    the detection day; next_release is the KPI's first calendar.json date after released_at; newest first."""
    problems = []
    shown = {(v["kpi_key"], v["geography"]): v for v in latest.get("values", [])}
    allowed = set(briefs.get("geographies", []))
    generated = _utc(briefs["generated_at"])
    window = timedelta(days=briefs.get("window_days", 0))
    dates: dict[str, list[str]] = {}
    for r in calendar.get("releases", []):
        for k in r["kpi_keys"]:
            dates.setdefault(k, []).append(r["date"])
    detections = {}
    for d in briefs.get("detections", []):
        key = (d["kpi_key"], d["geography"], d["period"])
        if key in detections:
            problems.append(f"briefs.json detections {key}: occurs twice")
        detections[key] = d
        if not timedelta(0) <= generated - _utc(d["detected_at"]) <= window:
            problems.append(f"briefs.json detections {key}: detected_at {d['detected_at']} outside the window")
    seen = set()
    entries = briefs.get("briefs", [])
    order = [(b["detected_at"], b["released_at"]) for b in entries]
    if order != sorted(order, reverse=True):
        problems.append("briefs.json: briefs are not sorted newest first (detected_at, released_at)")
    for b in entries:
        where = f"briefs.json {b['kpi_key']} {b['geography']}"
        if (b["kpi_key"], b["geography"]) in seen:
            problems.append(f"{where}: occurs twice")
        seen.add((b["kpi_key"], b["geography"]))
        if b["geography"] not in allowed:
            problems.append(f"{where}: geography not in the file's geographies")
        if not timedelta(0) <= generated - _utc(b["detected_at"]) <= window:
            problems.append(f"{where}: detected_at {b['detected_at']} is not within window_days of generated_at")
        found = detections.get((b["kpi_key"], b["geography"], b["period"]))
        if found is None or found["detected_at"] != b["detected_at"]:
            problems.append(f"{where}: no detections entry with its period and detected_at")
        if b["released_at_source"] == "detected" and b["released_at"] != b["detected_at"][:10]:
            problems.append(f"{where}: released_at {b['released_at']} of source detected is not the detection day")
        later = sorted(d for d in dates.get(b["kpi_key"], []) if d > b["released_at"])
        if b["next_release"] != (later[0] if later else None):
            problems.append(
                f"{where}: next_release {b['next_release']} is not the first calendar date after released_at"
            )
        if b["next_release"] is not None and b["next_release"] <= b["released_at"]:
            problems.append(f"{where}: next_release {b['next_release']} is not after released_at {b['released_at']}")
        v = shown.get((b["kpi_key"], b["geography"]))
        kpi = kpis.get(b["kpi_key"])
        doc = series.get(b["kpi_key"])
        if v is None or kpi is None or doc is None:
            problems.append(f"{where}: no latest.json value, catalog KPI or series.json")
            continue
        for field in ("source_key", "unit_key", "period", "value", "previous_period", "previous_value"):
            if b[field] != v[field]:
                problems.append(f"{where}: {field} {b[field]!r} is not latest.json's {v[field]!r}")
        for field in ("year_ago_value", "flags"):
            if b[field] != v[field]:
                problems.append(f"{where}: {field} {b[field]!r} is not latest.json's {v[field]!r}")
        if (b["year_ago_period"] is None) != (b["year_ago_value"] is None):
            problems.append(f"{where}: year_ago_period and year_ago_value must both be set or both be null")
        if b["year_ago_period"] is not None and period_ordinal(b["period"]) - period_ordinal(b["year_ago_period"]) != {
            "M": 12,
            "Q": 4,
        }.get(kpi["frequency"]):
            problems.append(f"{where}: year_ago_period {b['year_ago_period']} is not a year before {b['period']}")
        candidates = [
            s
            for s in doc["series"]
            if s["geography"] == b["geography"]
            and s["source_key"] == b["source_key"]
            and not s["members"]
            and "frequency" not in s
        ]
        if len(candidates) != 1 or b["period"] not in doc["periods"]:
            problems.append(f"{where}: no single total series of {b['source_key']} with period {b['period']}")
            continue
        values = candidates[0]["values"]
        at = doc["periods"].index(b["period"])
        if values[at] != b["value"]:
            problems.append(f"{where}: value {b['value']} is not series.json's {values[at]}")
        if b["year_ago_period"] is not None:
            ago = doc["periods"].index(b["year_ago_period"]) if b["year_ago_period"] in doc["periods"] else None
            if ago is None or values[ago] != b["year_ago_value"]:
                problems.append(f"{where}: year_ago_value {b['year_ago_value']} is not series.json's value")
        unit = brief_change_unit(kpi["aggregation"], b["unit_key"], values)
        if b["change_unit"] != unit:
            problems.append(f"{where}: change_unit {b['change_unit']} is not {unit}")
        if b["change"] != brief_change(b["value"], b["previous_value"], unit):
            problems.append(f"{where}: change {b['change']} does not follow from the values")
        if b["year_ago_change"] != brief_change(b["value"], b["year_ago_value"], unit):
            problems.append(f"{where}: year_ago_change {b['year_ago_change']} does not follow from the values")
        expected = brief_extreme(doc["periods"], values, at, briefs.get("extreme_min_periods", 12))
        if b["extreme"] != expected:
            problems.append(f"{where}: extreme {b['extreme']} is not {expected}")
    return problems
