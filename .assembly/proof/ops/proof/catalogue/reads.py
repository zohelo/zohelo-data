"""Scenario check of CAT-009: how often is it read.

Written by the architect before the code. The door writes one small file per read, _control/reads/<day>/<id>.json with
{"name": "kpi:unemployment_rate", "reader": "explorer", "day": "2026-12-26"}
(.assembly/agreed/portal/worker/src/catalogue/count.js). What the coder also has to know:

warehouse/catalogue/reads.py
    TABLE = "meta.catalogue_read" with the columns name, reader, day (texts) and reads (a whole number)
    added(counts) -> list[dict]    The rows of the table for the contents of these files, sorted by name, reader and
                  day.
    rows(catalog) -> list[dict]    All rows of the table, [] when it does not exist.
    sentence(name, rows, today, files=None) -> str
                  "7 reads in 90 days: explorer 5, program 2" for a table; "0 reads in 90 days";
                  "1 read in 12 days: portal 1".
                  The readers in the order portal, explorer, program, without those that have none. Numbers from
                  1,000 on have a comma. It counts the 90 days before today, without today. When the first day of all
                  rows is less than 90 days ago, it says since how many days there are counts. Without any row the
                  text is "". The name of a KPI begins with "kpi:". Its text goes on with "; files: not counted", or
                  "; files: 1,204" when files, the number of direct reads from the storage, is given. Nothing gives
                  this number today.
    main(today: str = "") -> int
                  Adds up the files of all days before today (the day of now in UTC when left out), appends the rows
                  to TABLE, then removes these files. The group meta and the table are made when they are missing. A day
                  that is in the table already is not added again, only its files are removed: a run that stopped in
                  between must not count twice. Files of today stay. It prints "<n> reads added", n is the number of
                  files, and answers 0. The store: r2.catalog() and r2.storage_client() (from ingestion.common import
                  r2).
warehouse/catalogue/light_file.py
    main() gives every entry of the kinds table and kpi the name "reads" with its sentence (today is the day of
                  "made", the name of a table is that of its entry). An empty sentence is left out, so without the
                  table nothing changes.
warehouse/catalogue/steps.yaml
    catalogue.reads: {run: "warehouse.catalogue.reads:main", after: gold.publish}
"""

from __future__ import annotations

import contextlib
from datetime import date, timedelta
import importlib
import io
import json
from typing import Any

from ops.proof.cases import Cases
from ops.proof.small_files import bucket
from ops.proof.step_line import step_line
from ops.proof.store import Store
from ops.proof.tables import tables

PROVES = ["warehouse/catalogue/reads.py", "warehouse/catalogue/light_file.py", "warehouse/catalogue/steps.yaml"]
KPI, FACT, OLD = "kpi:unemployment_rate", "gold.fact_labour_market_monthly", "gold.dim_sex"
TODAY = "2026-12-27"
LAKE = "STORAGE_LAKEHOUSE_BUCKET_NAME"


def module() -> Any:
    """The program under proof."""
    return importlib.import_module("warehouse.catalogue.reads")


def ago(days: int) -> str:
    """The day that is so many days before today."""
    return (date.fromisoformat(TODAY) - timedelta(days=days)).isoformat()


def one(name: str, reader: str, days: int = 1, reads: int | None = None) -> dict[str, Any]:
    """The content of a file, or a row of the table when the number of reads is given."""
    return {"name": name, "reader": reader, "day": ago(days)} | ({} if reads is None else {"reads": reads})


DAY = [one(KPI, "program")] * 2 + [one(KPI, "explorer")] * 5
KEPT = [one(KPI, "explorer", 1, 5), one(KPI, "program", 90, 2), one(KPI, "portal", 0, 9), one(KPI, "portal", 91, 9)]
KEPT += [one(FACT, "portal", 3, 1204), one(FACT, "explorer", 5, 1), one(OLD, "portal", 91, 3)]


def day_ends() -> str:
    """The counts of the KPI after the day."""
    found = {row["reader"]: row["reads"] for row in module().added(DAY) if row["name"] == KPI}
    return ", ".join(f"{reader} {reads}" for reader, reads in found.items())


def in_store(store: Store) -> list[Any]:
    """Two days with a run each; before the second a file of a day that was counted is there again."""
    from ingestion.common import r2

    def put(counts: list[dict[str, Any]]) -> None:
        for number, count in enumerate(counts):
            key = f"_control/reads/{count['day']}/{number}.json"
            r2.storage_client().put_object(Bucket=r2.req(LAKE), Key=key, Body=json.dumps(count).encode())

    def left() -> list[str]:
        found = r2.storage_client().list_objects_v2(Bucket=r2.req(LAKE), Prefix="_control/reads/")
        return [entry["Key"] for entry in found.get("Contents", [])]

    def table() -> list[tuple[Any, ...]]:
        rows = store.rows("meta.catalogue_read")
        return sorted((row["day"], row["name"], row["reader"], row["reads"]) for row in rows)

    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        put([*DAY, one(FACT, "portal", 0)])
        codes = [module().main(TODAY)]
        first, stay = table(), left()
        put([one(KPI, "explorer")])
        codes.append(module().main((date.fromisoformat(TODAY) + timedelta(days=1)).isoformat()))
    return [codes, first, stay, [row for row in table() if row not in first], left(), out.getvalue().split("\n")]


def file(kept: list[dict[str, Any]] | None) -> dict[str, Any]:
    """The sentence of every entry in the light file."""
    names = ("key", "kind", "name", "name_en", "details", "written")
    held = [("table", FACT), ("table", OLD), ("kpi", KPI.removeprefix("kpi:")), ("source", "mrpips")]
    entries = [dict(zip(names, (f"{kind}:{name}", kind, name, "x", "{}", ""), strict=True)) for kind, name in held]
    steps = [{"from_name": FACT, "to_name": KPI}]
    lake = {"meta.catalogue_entry": entries, "meta.catalogue_link": steps}
    lake |= {} if kept is None else {"meta.catalogue_read": kept}
    with bucket() as files, tables(lake), contextlib.redirect_stdout(io.StringIO()):
        importlib.import_module("warehouse.catalogue.light_file").main(f"{TODAY}T03:42:00Z")
    found = files.json("06_published/portal/v1/catalogue.json")["entries"]
    return {entry["name"]: entry.get("reads", "") for entry in found}


def main() -> int:
    """All scenarios of CAT-009."""
    cases = Cases()
    cases.same("S-CAT-009-1", "5 and 2", found=day_ends, expected="explorer 5, program 2")
    cases.same(
        "S-CAT-009-1",
        "the rows of the table",
        found=lambda: module().added([*DAY, one(FACT, "portal"), one(KPI, "explorer", 2)]),
        expected=[
            one(FACT, "portal", 1, 1),
            one(KPI, "explorer", 2, 1),
            one(KPI, "explorer", 1, 5),
            one(KPI, "program", 1, 2),
        ],
    )
    with Store() as store:
        cases.same(
            "S-CAT-009-1",
            "two runs: today waits, nothing is counted twice, the files go",
            found=lambda: in_store(store),
            expected=[
                [0, 0],
                [(ago(1), KPI, "explorer", 5), (ago(1), KPI, "program", 2)],
                [f"_control/reads/{TODAY}/7.json"],
                [(TODAY, FACT, "portal", 1)],
                [],
                ["7 reads added", "1 reads added", ""],
            ],
        )
    cases.same(
        "S-CAT-009-2",
        "nobody has read it for 90 days",
        found=lambda: module().sentence(OLD, KEPT, TODAY),
        expected="0 reads in 90 days",
    )
    cases.same(
        "S-CAT-009-2",
        "read tables, and counts that began a few days ago",
        found=lambda: [
            module().sentence(FACT, KEPT, TODAY),
            module().sentence(FACT, KEPT[5:6], TODAY),
            module().sentence(OLD, KEPT[:1], TODAY),
            module().sentence(OLD, [], TODAY),
        ],
        expected=[
            "1,205 reads in 90 days: portal 1,204, explorer 1",
            "1 read in 5 days: explorer 1",
            "0 reads in 1 day",
            "",
        ],
    )
    cases.same(
        "S-CAT-009-2",
        "it stands in the file that the pages read",
        found=lambda: [file(KEPT), file(None)],
        expected=[
            {FACT: "1,205 reads in 90 days: portal 1,204, explorer 1", OLD: "0 reads in 90 days", "mrpips": ""}
            | {"unemployment_rate": "7 reads in 90 days: explorer 5, program 2; files: not counted"},
            dict.fromkeys((FACT, OLD, "mrpips", "unemployment_rate"), ""),
        ],
    )
    cases.same(
        "S-CAT-009-3",
        "no number",
        found=lambda: module().sentence(KPI, KEPT, TODAY).split("; ")[-1],
        expected="files: not counted",
    )
    cases.same(
        "S-CAT-009-3",
        "with a number, and a KPI nobody asked the portal for",
        found=lambda: [module().sentence(KPI, KEPT, TODAY, 1204), module().sentence("kpi:wages", KEPT, TODAY, 0)],
        expected=["7 reads in 90 days: explorer 5, program 2; files: 1,204", "0 reads in 90 days; files: 0"],
    )
    cases.same(
        "S-CAT-009-1",
        "the step in every build",
        found=lambda: step_line("warehouse/catalogue/steps.yaml", "catalogue.reads"),
        expected="warehouse.catalogue.reads:main, after: gold.publish",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
