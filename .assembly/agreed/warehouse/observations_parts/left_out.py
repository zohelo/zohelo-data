"""Which series stay out of Gold, and why (FACTS-004). The reasons stand in left_out.yaml, a list of

- reason: "text, not a number"          the words up to the first comma are the short name in reports
  source: gus_dbw
  series: ["gus_dbw:1013_396_93_4:*"]   patterns of series_key; * stands for any text, nothing else is special
"""

from pathlib import Path

LIST = Path(__file__).with_name("left_out.yaml")


def take_out(build: Path, target: Path, source: str) -> dict[str, int]:
    """Writes the rows of the build step that stay to `target`; the number of series left out by short name."""


def wrong_period(build: Path) -> str:
    """ "period 9999: 1 value; period 1899: 2 values" for years outside 1900 to 2100 (gold.dim_calendar), else ""."""
