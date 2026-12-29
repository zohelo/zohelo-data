"""Scenario check of DIM-019: the Polish codes of NUTS 2027 stand in the list nuts_pl.

Written by the architect before the code. The list warehouse/seeds/nuts_pl.csv is finished. Its new rows come from the
official list of Eurostat (GISCO, https://gisco-services.ec.europa.eu/distribution/v2/nuts/csv/NUTS_AT_2027.csv, read on
27 December 2026): Poland has 98 regions in 2027, and the only change since 2021 is PL613 (Bydgosko-toruński), split
into PL61A (Bydgoski) and PL61B (Toruński). PL613 keeps its row, because the data until 2026 has that code.

Left for warehouse/seeds/_seeds.yml: the column valid_from with the type `date`, the relation `from_2027` in the
accepted values, and one sentence about both in the description. The rows of before are kept in
ops/proof/samples/dimensions/nuts_pl_before.csv.
"""

from __future__ import annotations

import csv
from datetime import date
import io

import yaml

from ops.proof.cases import Cases
from ops.proof.product import listed, tables
from ops.proof.store import ROOT, Store, sample

PROVES = ["warehouse/seeds/nuts_pl.csv", "warehouse/seeds/_seeds.yml"]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all

# Every Polish code of the official list of 2027, without the country itself.
OFFICIAL = """
PL2 PL21 PL213 PL214 PL217 PL218 PL219 PL21A PL22 PL224 PL225 PL227 PL228 PL229 PL22A PL22B PL22C
PL4 PL41 PL411 PL414 PL415 PL416 PL417 PL418 PL42 PL424 PL426 PL427 PL428 PL43 PL431 PL432
PL5 PL51 PL514 PL515 PL516 PL517 PL518 PL52 PL523 PL524
PL6 PL61 PL616 PL617 PL618 PL619 PL61A PL61B PL62 PL621 PL622 PL623 PL63 PL633 PL634 PL636 PL637 PL638
PL7 PL71 PL711 PL712 PL713 PL714 PL715 PL72 PL721 PL722
PL8 PL81 PL811 PL812 PL814 PL815 PL82 PL821 PL822 PL823 PL824 PL84 PL841 PL842 PL843
PL9 PL91 PL911 PL912 PL913 PL92 PL921 PL922 PL923 PL924 PL925 PL926
"""
WARNINGS = ["eurostat_nuts_pl_keys", "eurostat_nuts_pl_listed"]  # they need the tables of Eurostat


def rows() -> dict[str, dict[str, str]]:
    text = (ROOT / PROVES[0]).read_text(encoding="utf-8")
    return {row["nuts_code"]: row for row in csv.DictReader(io.StringIO(text))}


def missing() -> str:
    """The codes of 2027 that are neither a current one nor a new one of 2027."""
    known = {code for code, row in rows().items() if row["relation"] in ("current", "from_2027")}
    codes = OFFICIAL.split()
    absent = [code for code in codes if code not in known]
    return f"{len(codes)} codes, {len(absent)} missing" + (f": {', '.join(absent)}" if absent else "")


def new_rows() -> list[tuple[str | None, ...]]:
    columns = ("nuts_code", "nuts_level", "name_en", "geography_key", "related_keys", "valid_from")
    return [tuple(row.get(name) for name in columns) for row in rows().values() if row["relation"] == "from_2027"]


def differences() -> str:
    """The rows of before in the list of today; the new last column is empty for them."""
    before = list(csv.DictReader(io.StringIO(sample("dimensions", "nuts_pl_before.csv").decode("utf-8"))))
    today = rows()
    changed = [row["nuts_code"] for row in before if today.get(row["nuts_code"]) != {**row, "valid_from": ""}]
    return f"{len(changed)} differences"


def present_tests(store: Store) -> str:
    """The list is loaded with its tests; a test that returns a row stops the build."""
    tables(store, "nuts_pl", "eurostat_nuts_pl_current", "eurostat_nuts_pl_former", tests=True, without=WARNINGS)
    first = {row["valid_from"] for row in listed(store, "nuts_pl") if row["relation"] == "from_2027"}
    return f"0 rows returned, new codes from {', '.join(map(repr, first))}"


def described() -> bool:
    seeds = yaml.safe_load((ROOT / PROVES[1]).read_text(encoding="utf-8"))["seeds"]
    return "from_2027" in next(seed for seed in seeds if seed["name"] == "nuts_pl")["description"]


def main() -> int:
    cases = Cases()
    cases.same("S-DIM-019-1", "the official list", found=missing, expected="98 codes, 0 missing")
    cases.same(
        "S-DIM-019-1",
        "the new codes of 2027",
        found=new_rows,
        expected=[
            ("PL61A", "3", "Bydgoski", "NUTS:PL61A", "BDL:040410600000", "2027-01-01"),
            ("PL61B", "3", "Toruński", "NUTS:PL61B", "BDL:040410600000", "2027-01-01"),
        ],
    )
    cases.same("S-DIM-019-2", "the rows of before", found=differences, expected="0 differences")
    with Store() as store:
        cases.same(
            "S-DIM-019-3",
            "the list is loaded with eurostat_nuts_pl_current and eurostat_nuts_pl_former",
            found=lambda: present_tests(store),
            expected=f"0 rows returned, new codes from {date(2027, 1, 1)!r}",
        )
    cases.same("S-DIM-019-3", "the description says what from_2027 is", found=described, expected=True)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
