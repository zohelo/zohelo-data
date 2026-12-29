"""Which series stay out of Gold, and why (FACTS-004). The reasons stand in left_out.yaml, a list of

- reason: "text, not a number"          the words up to the first comma are the short name in reports
  source: gus_dbw
  series: ["gus_dbw:1013_396_93_4:*"]   patterns of series_key; * stands for any text, nothing else is special
"""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any

import duckdb
import yaml

LIST = Path(__file__).with_name("left_out.yaml")

FIRST_YEAR = 1900  # the years gold.dim_calendar holds: a period outside them refuses the block

LAST_YEAR = 2100

# the key of a series as Gold makes it (warehouse/macros/poc_blocks.sql poc_series_key)
SERIES_KEY = (
    "measure_key || '|' || geography_key "
    "|| case when geography_key = '_X' then ':' || coalesce(geography_source_code, '') else '' end "
    "|| '|' || breakdown_json"
)


def quoted(path: Path) -> str:
    """The path as the text of a SQL string."""
    return str(path).replace("'", "''")


def entries(source: str) -> list[dict[str, Any]]:
    """The reasons of the source, in the order of left_out.yaml."""
    listed = yaml.safe_load(LIST.read_text(encoding="utf-8")) or []
    return [entry for entry in listed if entry["source"] == source]


def short_name(reason: str) -> str:
    """The words of a reason up to the first comma: its name in reports."""
    return reason.partition(",")[0]


def pattern(text: str) -> re.Pattern[str]:
    """A series pattern as a regular expression: * is any text, other characters stand for themselves."""
    return re.compile(".*".join(re.escape(part) for part in text.split("*")), re.DOTALL)


def reason_texts(source: str) -> dict[str, str]:
    """The full reason of each short name of the source."""
    return {short_name(entry["reason"]): entry["reason"] for entry in entries(source)}


def names_of(keys: list[str], source: str) -> dict[str, list[str]]:
    """The series keys each reason of the source names; a key goes to the first reason that names it."""
    rules = [(short_name(e["reason"]), [pattern(text) for text in e["series"]]) for e in entries(source)]
    found: dict[str, list[str]] = {}
    for key in keys:
        for word, patterns in rules:
            if any(p.fullmatch(key) for p in patterns):
                found.setdefault(word, []).append(key)
                break
    return found


def take_out(build: Path, target: Path, source: str) -> dict[str, int]:
    """Writes the rows of the build step that stay to `target`; the number of series left out by short name."""
    con = duckdb.connect()
    try:
        keys = con.execute(f"select distinct {SERIES_KEY} from read_parquet('{quoted(build)}')").fetchall()
        found = names_of([row[0] for row in keys], source)
        gone = [key for names in found.values() for key in names]
        con.execute("create table gone as select unnest(cast(? as varchar[])) as series_key", [gone])
        con.execute(
            f"copy (select * from read_parquet('{quoted(build)}') "
            f"where ({SERIES_KEY}) not in (select series_key from gone)) to '{quoted(target)}' (format parquet)"
        )
    finally:
        con.close()
    return {word: len(names) for word, names in found.items()}


def wrong_period(build: Path) -> str:
    """ "period 9999: 1 value; period 1899: 2 values" for years outside 1900 to 2100 (gold.dim_calendar), else ""."""
    con = duckdb.connect()
    try:
        rows = con.execute(
            f"select extract(year from date_key) as year, count(*) from read_parquet('{quoted(build)}') "
            f"where extract(year from date_key) not between {FIRST_YEAR} and {LAST_YEAR} group by 1 order by 1"
        ).fetchall()
    finally:
        con.close()
    return "; ".join(f"period {year}: {number} value{'' if number == 1 else 's'}" for year, number in rows)
