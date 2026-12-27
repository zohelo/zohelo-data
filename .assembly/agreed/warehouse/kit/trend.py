"""Ready analysis: the trend without the season (KITS-009). python -m warehouse.kit.trend <kit file> <column> [area]"""

import pandas as pd


def parts(values: pd.Series) -> tuple[pd.Series, pd.Series]:
    """(trend, season) of a monthly or quarterly series; season adds up to 0 over a year. ValueError "36 needed" below
    three years of months ("12 needed" for quarters), "monthly or quarterly values only", "1 period is missing"."""


def change(values: pd.Series) -> float:
    """The mean change of the trend from one period to the next; 0.0 when it is not larger than twice its error."""


def sentence(values: pd.Series) -> str:
    """ "rises by 1.0 a month", "falls by 0.5 a quarter" or "stays"."""


def main(arguments: list[str]) -> int:
    """Prints the sentence."""
