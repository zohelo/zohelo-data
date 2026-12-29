"""Ready analysis: the trend without the season of a monthly or quarterly series (KITS-009).

python -m warehouse.kit.trend <kit file> <column> [area]
"""

from __future__ import annotations

import io
import sys
import zipfile

import pandas as pd

MONTHLY = ("month", 12, 36)  # unit, periods in a year, periods needed for the analysis
QUARTERLY = ("quarter", 4, 12)
MONTH_DAYS = (27, 31)  # the days between two months
QUARTER_DAYS = (89, 92)  # the days between two quarters


def _check(values: pd.Series) -> tuple[str, int, int]:
    """The rule (unit, periods in a year, periods needed) of a sorted series; refuses what cannot be analysed."""
    gap = values.index.to_series().diff().dt.days.median()
    if MONTH_DAYS[0] <= gap <= MONTH_DAYS[1]:
        rule = MONTHLY
    elif QUARTER_DAYS[0] <= gap <= QUARTER_DAYS[1]:
        rule = QUARTERLY
    else:
        raise ValueError("monthly or quarterly values only")
    period = rule[1]
    needed = rule[2]
    if len(values) < needed:
        raise ValueError(f"{needed} needed")
    full = pd.date_range(values.index.min(), values.index.max(), freq="MS" if period == 12 else "QS")
    missing = len(full) - len(values)
    if missing:
        raise ValueError("1 period is missing" if missing == 1 else f"{missing} periods are missing")
    return rule


def _season(detrended: pd.Series, period: int) -> pd.Series:
    """The average of the detrended values per month or quarter, centred so that a year adds up to 0."""
    keys = pd.Series(detrended.index.month if period == 12 else detrended.index.quarter, index=detrended.index)
    means = detrended.groupby(keys).mean()
    means = means - means.mean()
    return keys.map(means)


def parts(values: pd.Series) -> tuple[pd.Series, pd.Series]:
    """(trend, season) of a monthly or quarterly series; season adds up to 0 over a year."""
    ordered = values.sort_index()
    period = _check(ordered)[1]
    trend = ordered.rolling(period).mean().rolling(2).mean().shift(-(period // 2))
    season = _season(ordered - trend, period)
    return trend, season


def change(values: pd.Series) -> float:
    """The mean change of the trend from one period to the next; 0.0 when it is not larger than twice its error."""
    trend, _ = parts(values)
    steps = trend.dropna().diff().dropna()
    average = float(steps.mean())
    error = float(steps.std() / len(steps) ** 0.5)
    return 0.0 if abs(average) <= 2 * error else average


def sentence(values: pd.Series) -> str:
    """ "rises by 1.0 a month", "falls by 0.5 a quarter" or "stays"."""
    unit = _check(values.sort_index())[0]
    rate = change(values)
    if rate == 0.0:
        return "stays"
    word = "rises" if rate > 0 else "falls"
    return f"{word} by {abs(rate):.1f} a {unit}"


def period_start(text: str) -> pd.Timestamp:
    """The first day of a period written as 2015-01, 2015-Q1 or 2015."""
    code = "Q" if "Q" in text else "M" if "-" in text else "Y"
    return pd.Period(text, freq=code).start_time


def read_series(path: str, column: str, area: str) -> pd.Series:
    """The values of one column of one area of a kit file, by period."""
    with zipfile.ZipFile(path) as kit:
        frame = pd.read_csv(io.BytesIO(kit.read("table.csv")))
    if area:
        frame = frame[frame["area"] == area]
    if frame["area"].nunique() != 1:
        raise ValueError("give one area")
    frame = frame.dropna(subset=[column])
    index = pd.DatetimeIndex([period_start(text) for text in frame["period"].astype(str)])
    return pd.Series(frame[column].to_numpy(dtype=float), index=index)


def main(arguments: list[str]) -> int:
    """Prints the sentence for a column of a kit file; prints the reason and answers 1 when it is refused."""
    area = arguments[2] if len(arguments) > 2 else ""
    try:
        print(sentence(read_series(arguments[0], arguments[1], area)))
    except ValueError as error:
        print(f"refused: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
