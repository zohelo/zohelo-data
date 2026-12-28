"""Scenario check of CLEAN-006: the codes reach every value of GUS and Eurostat.

Written by the architect before the code. It builds parts of the three tables with warehouse/entity.py from small files.
What it relies on:

    value_code      the last column: the code of warehouse/clean_rules/value_codes.csv, empty for a normal value. The
                    SQL reads the list by its path from the root of the repository, where every load runs, with
                    all_varchar = true
    the value       is empty when the code is missing, secret or not_applicable and the publisher wrote nothing or 0;
                    another number stays, because no number of a publisher is dropped
    several signs   gus_dbw has three; the first of missing_reason_id, confidentiality_id and flag_id that has a code
                    counts
    the rest        all other columns stay as they are, the signs of the publisher too
"""

from __future__ import annotations

import importlib
from pathlib import Path
import tempfile
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from ops.proof.cases import Cases

PROVES = [
    "warehouse/entity/bdl_observations.sql",
    "warehouse/entity/dbw_observations.sql",
    "warehouse/entity/eurostat_observations.sql",
]
LIST = Path("warehouse/clean_rules/value_codes.csv")
WAITING = Path(".assembly/proof") / LIST
PAIRS = [f"id_{name}_{n}" for n in range(1, 10) for name in ("wymiar", "pozycja")]


def build(model: str, rows: list[dict[str, Any]], **lookups: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The part of one file with these rows, in their order."""
    with tempfile.TemporaryDirectory() as home:
        paths = {}
        for name, table in {"original": rows, **lookups}.items():
            paths[name] = str(Path(home) / f"{name}.parquet")
            kinds = {k: pa.int64() if isinstance(v, int) else pa.string() for k, v in table[0].items()}
            pq.write_table(pa.Table.from_pylist(table, schema=pa.schema(list(kinds.items()))), paths[name])
        new = Path(home) / "new.parquet"
        original = paths.pop("original")
        importlib.import_module("warehouse.entity").apply(model, original, new, lookups=paths)
        made = pq.read_table(new)
        if made.column_names[-1] != "value_code":
            raise ValueError(f"the last column is {made.column_names[-1]}")
        return made.to_pylist()


def bdl(text: str | None, sign: str | None) -> dict[str, Any]:
    """A value of GUS BDL with this sign."""
    row = {
        "subgroup_id": "P1",
        "unit_code": "012400000000",
        "unit_name": "ŚLĄSKIE",
        "dimension_values": "ogółem",
        "year": "2024",
        "value_text": text,
        "measure_unit": "osoba",
        "attribute": sign,
        "channel": "web_export",
        "part_index": 1,
        "source_row_number": 1,
        "source_version": "v1",
        "raw_sha256": "a" * 64,
    }
    variables = [{"variable_id": 7, "dimension_key": "ogółem"}]
    (found,) = build("bdl_observations", [row], variables=variables)
    return found


def dbw(text: str, missing: str | None, secret: str | None, flag: str | None) -> dict[str, Any]:
    """A value of GUS DBW with these three signs."""
    row = dict.fromkeys(["id_zmienna", "id_przekroj", *PAIRS, "id_okres", "id_sposob_prezentacji_miara"], "7")
    signs = {"id_brak_wartosci": missing, "id_tajnosci": secret, "id_flaga": flag}
    more = {"entity_id": "e", "id_daty": "2025", "precyzja": "1", "source_version": "v1", "raw_sha256": "a" * 64}
    (found,) = build("dbw_observations", [{**more, **row, **signs, "wartosc": text}])
    return found


def eurostat(text: str, sign: str | None) -> dict[str, Any]:
    """A value of Eurostat with this sign."""
    row = {
        "dataset_id": "nama",
        "freq_code": "A",
        "unit_code": "PC",
        "geo_code": "PL",
        "period_key": "2024",
        "value_text": text,
        "status_code": sign,
        "series_dimensions": "freq,unit,geo",
        "series_key": "A,PC,PL",
        "raw_sha256": "a" * 64,
        "source_version": "v1",
    }
    (found,) = build("eurostat_observations", [row])
    return found


def short(row: dict[str, Any], sign: str) -> str:
    """The value, its common code and the sign of the publisher."""
    value = "no value" if row["value"] is None else f"{row['value']:g}"
    beside = f', "{row[sign]}"' if row[sign] is not None else ""
    return f"{value}, {row['value_code'] or 'normal'}{beside}"


def zero() -> str:
    """A real 0 of all three publishers."""
    ends = {
        short(bdl("0", None), "attribute"),
        short(eurostat("0", None), "status_code"),
        short(dbw("0", None, None, None), "flag_id"),
    }
    return ends.pop() if len(ends) == 1 else str(sorted(ends))


def main() -> int:
    """All scenarios of CLEAN-006."""
    cases = Cases()
    placed = not LIST.exists() and WAITING.exists()
    if placed:  # the list waits beside this check until its issue is done
        LIST.parent.mkdir(parents=True, exist_ok=True)
        LIST.write_bytes(WAITING.read_bytes())
    try:
        for scenario, words, found, expected in (
            ("1", 'BDL sign "x"', lambda: short(bdl("0", "x"), "attribute"), 'no value, secret, "x"'),
            ("1", "BDL sign x, no number", lambda: short(bdl(None, "x"), "attribute"), 'no value, secret, "x"'),
            ("1", "BDL sign x, a number", lambda: short(bdl("3,5", "x"), "attribute"), '3.5, secret, "x"'),
            ("1", "BDL sign n", lambda: short(bdl("0", "n"), "attribute"), 'no value, missing, "n"'),
            ("1", "Eurostat, @C", lambda: short(eurostat(":", "@C"), "status_code"), 'no value, secret, "@C"'),
            ("1", "DBW, 38", lambda: short(dbw("0", "38", "43", "31"), "missing_reason_id"), 'no value, secret, "38"'),
            ("1", "DBW, 601", lambda: short(dbw("0", "253", "601", "29"), "flag_id"), 'no value, secret, "29"'),
            ("2", "1.2 p", lambda: short(eurostat("1.2", "p"), "status_code"), '1.2, provisional, "p"'),
            ("2", "DBW, 31", lambda: short(dbw("1,2", "253", "43", "31"), "flag_id"), '1.2, provisional, "31"'),
            ("2", "BDL sign s", lambda: short(bdl("1,2", "s"), "attribute"), '1.2, estimated, "s"'),
            ("3", "0", zero, "0, normal"),
            ("3", "0 with the sign z of BDL", lambda: short(bdl("0", "z"), "attribute"), '0, normal, "z"'),
            ("3", "0 with a provisional code", lambda: short(eurostat("0", "p"), "status_code"), '0, provisional, "p"'),
            ("3", "no value, no code", lambda: short(eurostat(":", None), "status_code"), "no value, normal"),
        ):
            cases.same(f"S-CLEAN-006-{scenario}", words, found=found, expected=expected)
    finally:
        if placed:
            LIST.unlink()
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
