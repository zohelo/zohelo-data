"""Scenario check of CAT-023: how often is it read.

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
from typing import Any

from ops.proof.cases import Cases
from ops.proof.small_files import bucket
from ops.proof.tables import tables

PROVES = ["warehouse/catalogue/reads.py", "warehouse/catalogue/light_file.py", "warehouse/catalogue/steps.yaml"]
KPI, FACT, OLD = "kpi:unemployment_rate", "gold.fact_labour_market_monthly", "gold.dim_sex"
TODAY = "2026-12-27"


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
    """All scenarios of CAT-023."""
    cases = Cases()
    cases.same(
        "S-CAT-023-2",
        "nobody has read it for 90 days",
        found=lambda: module().sentence(OLD, KEPT, TODAY),
        expected="0 reads in 90 days",
    )
    cases.same(
        "S-CAT-023-2",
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
        "S-CAT-023-2",
        "it stands in the file that the pages read",
        found=lambda: [file(KEPT), file(None)],
        expected=[
            {FACT: "1,205 reads in 90 days: portal 1,204, explorer 1", OLD: "0 reads in 90 days", "mrpips": ""}
            | {"unemployment_rate": "7 reads in 90 days: explorer 5, program 2; files: not counted"},
            dict.fromkeys((FACT, OLD, "mrpips", "unemployment_rate"), ""),
        ],
    )
    cases.same(
        "S-CAT-023-3",
        "no number",
        found=lambda: module().sentence(KPI, KEPT, TODAY).split("; ")[-1],
        expected="files: not counted",
    )
    cases.same(
        "S-CAT-023-3",
        "with a number, and a KPI nobody asked the portal for",
        found=lambda: [module().sentence(KPI, KEPT, TODAY, 1204), module().sentence("kpi:wages", KEPT, TODAY, 0)],
        expected=["7 reads in 90 days: explorer 5, program 2; files: 1,204", "0 reads in 90 days; files: 0"],
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
