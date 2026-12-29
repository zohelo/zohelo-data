"""Ready analysis: a simple forecast (KITS-011). python -m warehouse.kit.forecast <kit file> <column> [area]"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import zipfile

import numpy as np
import pandas as pd

Z80 = 1.2816  # the normal value that 80 of 100 values lie within, either side of the forecast
MONTHS_NEEDED = 48
QUARTERS_NEEDED = 20
WIDTH = 720
HEIGHT = 360
PAD = 30


def _season_length(known: pd.Series) -> int:
    """The number of periods in a year: 4 for quarters, 12 for months."""
    quarterly = any("Q" in str(label) for label in known.index)
    return 4 if quarterly else 12


def _design(times: np.ndarray, season: int) -> np.ndarray:
    """The columns of the trend and one indicator for each period of the season."""
    columns = [times.astype(float)]
    for position in range(season):
        columns.append((times % season == position).astype(float))
    return np.column_stack(columns)


def _predict(known: pd.Series, ahead: int, season: int) -> pd.DataFrame:
    """The forecast with its range, from a trend and a season fitted on the known periods."""
    needed = MONTHS_NEEDED if season == 12 else QUARTERS_NEEDED
    if len(known) < needed:
        raise ValueError(f"{needed} needed")
    fitted = _design(np.arange(len(known)), season)
    observed = known.to_numpy(dtype=float)
    coef = np.linalg.lstsq(fitted, observed, rcond=None)[0]
    resid = observed - fitted @ coef
    sigma = float(np.sqrt(resid @ resid / max(len(observed) - fitted.shape[1], 1)))
    times = np.arange(len(known), len(known) + ahead)
    value = _design(times, season) @ coef
    band = Z80 * sigma
    return pd.DataFrame({"value": value, "low": value - band, "high": value + band})


def forecast(known: pd.Series, ahead: int = 12) -> pd.DataFrame:
    """The next periods with the columns "value", "low" and "high" (the range that holds 80 of 100 values). ValueError
    "48 needed" ("20 needed" for quarters)."""
    season = _season_length(known)
    made = _predict(known, ahead, season)
    freq = "Q" if season == 4 else "M"
    last = pd.Period(str(known.index[-1]), freq=freq)
    made.index = [str(last + step) for step in range(1, ahead + 1)]
    return made


def test(values: pd.Series) -> tuple[pd.DataFrame, float, float]:
    """(forecast of the last 12 months or 4 quarters made from the values before them, its error, the error of the
    simplest guess, which is the last value before them). An error is the mean distance from the true values."""
    horizon = 4 if _season_length(values) == 4 else 12
    known = values.iloc[:-horizon]
    made = forecast(known, horizon)
    made.index = values.index[-horizon:]
    true = values.iloc[-horizon:]
    error = float((made["value"] - true).abs().mean())
    guess = float((true - known.iloc[-1]).abs().mean())
    return made, error, guess


def sentence(error: float, guess: float) -> str:
    """ "error 1.2, simplest guess 1.9"; when the error is larger, after it ". Worse than the last value. Do not
    use."."""
    text = f"error {error:.1f}, simplest guess {guess:.1f}"
    if error > guess:
        text += ". Worse than the last value. Do not use."
    return text


def _pixel(index: int, count: int, value: float, low: float, high: float) -> tuple[float, float]:
    """The place in the picture of the value at the index."""
    x = PAD + (WIDTH - 2 * PAD) * index / max(count - 1, 1)
    y = HEIGHT - PAD - (HEIGHT - 2 * PAD) * (value - low) / max(high - low, 1e-9)
    return x, y


def _points(places: list[tuple[float, float]]) -> str:
    """The places written as the points of an SVG element."""
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in places)


def _svg(series: pd.Series, made: pd.DataFrame) -> str:
    """The series as a line, the forecast as a line and its range as a band, in an SVG picture."""
    count = len(series)
    start = count - len(made)
    everything = np.concatenate(
        [series.to_numpy(dtype=float), made["low"].to_numpy(dtype=float), made["high"].to_numpy(dtype=float)]
    )
    low, high = float(everything.min()), float(everything.max())
    actual = [_pixel(i, count, v, low, high) for i, v in enumerate(series.to_numpy(dtype=float))]
    predicted = [_pixel(start + i, count, v, low, high) for i, v in enumerate(made["value"].to_numpy(dtype=float))]
    upper = [_pixel(start + i, count, v, low, high) for i, v in enumerate(made["high"].to_numpy(dtype=float))]
    lower = [_pixel(start + i, count, v, low, high) for i, v in enumerate(made["low"].to_numpy(dtype=float))]
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}">\n'
        f'<polygon points="{_points(upper + lower[::-1])}" fill="#cfe3f5"/>\n'
        f'<polyline points="{_points(actual)}" fill="none" stroke="#333333"/>\n'
        f'<polyline points="{_points(predicted)}" fill="none" stroke="#1565c0"/>\n'
        "</svg>\n"
    )


def _parser() -> argparse.ArgumentParser:
    """The arguments of the command."""
    parser = argparse.ArgumentParser(description="A simple forecast with its range.")
    parser.add_argument("kit", help="the kit file")
    parser.add_argument("column", help="the column to forecast")
    parser.add_argument("area", nargs="?", help="only the rows of this area")
    return parser


def _is_period(text: str) -> bool:
    """True when the text names a month or a quarter."""
    for freq in ("M", "Q"):
        try:
            pd.Period(text, freq=freq)
        except ValueError:
            continue
        return True
    return False


def _period_column(table: pd.DataFrame) -> str:
    """The name of the column whose first value names a month or a quarter."""
    for name in table.columns:
        if _is_period(str(table[name].iloc[0])):
            return str(name)
    raise ValueError("no column with months or quarters")


def _load(path: str, column: str, area: str | None) -> pd.Series:
    """The column of the kit file as a series over its months or quarters."""
    with zipfile.ZipFile(path) as kit, kit.open("table.csv") as handle:
        table = pd.read_csv(handle, encoding="utf-8")
    table = table.set_index(_period_column(table))
    if area is not None:
        table = table[table["area"] == area]
    return table[column].astype(float)


def main(arguments: list[str]) -> int:
    """Prints the sentence and writes forecast.svg into the present folder: the series, the forecast and its range."""
    options = _parser().parse_args(arguments)
    series = _load(options.kit, options.column, options.area)
    made, error, guess = test(series)
    print(sentence(error, guess))
    Path("forecast.svg").write_text(_svg(series, made), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
