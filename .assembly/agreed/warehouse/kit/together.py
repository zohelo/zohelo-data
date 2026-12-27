"""Ready analysis: do two series move together (KITS-010).
python -m warehouse.kit.together <kit file> <column> <column> [area]"""

import pandas as pd

NO_PROOF = "This is no proof of a cause."


def link(first: pd.Series, second: pd.Series) -> tuple[int, float] | None:
    """(delay, strength) of the strongest link between the changes of the two series, both without their season, or
    None. A delay of 3: the second follows the first by 3 periods. Delays of up to 12 months or 4 quarters are tried.
    A link counts when its strength (correlation) is above 3.5 divided by the root of the number of pairs. ValueError
    "36 needed" ("12 needed" for quarters) when fewer periods have both values."""


def sentence(first: pd.Series, second: pd.Series) -> str:
    """ "no link between the changes", or "strongest 3 months later: 0.81" ("1 month earlier", "2 quarters later", "in
    the same month"); after it always ". " and NO_PROOF."""


def main(arguments: list[str]) -> int:
    """Prints the sentence."""
