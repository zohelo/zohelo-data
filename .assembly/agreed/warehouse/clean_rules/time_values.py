"""Texts of Eurostat that are neither a number nor a time (CLEAN-004)."""

from pathlib import Path


def before_replace(table: str, new: Path, source: list[Path]) -> str:
    """Never refuses. For silver.eurostat_observations "yes: 1:75 (1), abc (3) in tus_20age": the texts of the column
    value_text of the original file in their order, how often each occurs, and dataset_id; "yes" when there is none and
    for every other table. ":" and an empty text mean that there is no value and are not listed. A time is hours and
    two digits of minutes up to 59 with the unit TIME_SP or PTP_TIME; with another unit it is listed, and so is a
    number with one of these two units."""
