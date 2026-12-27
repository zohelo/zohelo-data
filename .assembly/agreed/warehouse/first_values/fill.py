"""Earlier values of the main series from the original files in the Archive (KITS-002), started by hand."""

from typing import Any


def history(files: list[dict[str, Any]], kept: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The rows to add, in the form of keep.COLUMNS. files: {"seen": "2026-10-01", "raw_sha256": "...", "values":
    {(series, area, period): value}}, in any order. A row begins with the first file that has the value and ends with
    the first later file that has another one. Only what was seen before the first kept row of a series, area and period
    is added, and the last of these rows ends on the day of that kept row. A last row with the same value as the kept
    one is left out; then the row before it ends on that day."""


def main() -> int:
    """Reads the files of the series with "row" in series.yaml and writes the rows by keep.write. Answers 0.

    The files: r2.landing_objects(client, STORAGE_LANDING_BUCKET_NAME, "eurostat"), area "data", entity = the dataset of
    the code in small or capital letters ("eurostat:NAMQ_10_GDP:..." -> namq_10_gdp); read at r2.archive_key, or at
    their own key while they are "present". seen is the day of "ingested". A file is the TSV of Eurostat, packed with
    gzip: "freq,unit,s_adj,na_item,geo\\TIME_PERIOD", then the periods; a value may have a flag behind it ("3.7 p"),
    ":" is no value. A file that cannot be read is named and the others are used. At the end one notice "first values
    filled" with {"files": used, "unreadable": [keys], "added": rows, "no reader": [sources of series without
    "row"]}."""
