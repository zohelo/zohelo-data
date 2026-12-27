"""Ready analysis: a simple forecast (KITS-011). python -m warehouse.kit.forecast <kit file> <column> [area]"""

import pandas as pd


def forecast(known: pd.Series, ahead: int = 12) -> pd.DataFrame:
    """The next periods with the columns "value", "low" and "high" (the range that holds 80 of 100 values). ValueError
    "48 needed" ("20 needed" for quarters)."""


def test(values: pd.Series) -> tuple[pd.DataFrame, float, float]:
    """(forecast of the last 12 months or 4 quarters made from the values before them, its error, the error of the
    simplest guess, which is the last value before them). An error is the mean distance from the true values."""


def sentence(error: float, guess: float) -> str:
    """ "error 1.2, simplest guess 1.9"; when the error is larger, after it ". Worse than the last value. Do not
    use."."""


def main(arguments: list[str]) -> int:
    """Prints the sentence and writes forecast.svg into the present folder: the series, the forecast and its range."""
